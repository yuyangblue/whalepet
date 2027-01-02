#![cfg_attr(target_os = "windows", windows_subsystem = "windows")]

use serde_json::{json, Value};
use std::io::{BufRead, BufReader, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{mpsc, Arc, Mutex};
use std::thread;
use std::time::Duration;
use tauri::menu::{Menu, MenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{Emitter, Manager, State};

#[derive(Clone)]
struct SidecarConfig {
    program: PathBuf,
    script: Option<PathBuf>,
    working_dir: Option<PathBuf>,
    app_dir: PathBuf,
    preferred_port: u16,
}

fn find_uv_python() -> Option<PathBuf> {
    let mut command = Command::new("uv");
    command.args(["python", "find", "3.12"]);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000); // CREATE_NO_WINDOW
    }
    let output = command.output().ok()?;
    if !output.status.success() {
        return None;
    }
    let path = PathBuf::from(String::from_utf8_lossy(&output.stdout).trim().to_string());
    path.is_file().then_some(path)
}

fn bundled_sidecar_at(root: &Path) -> Option<PathBuf> {
    let name = if cfg!(windows) {
        "whalepet-sidecar.exe"
    } else {
        "whalepet-sidecar"
    };
    let path = root.join("sidecar").join(name);
    path.is_file().then_some(path)
}

fn find_bundled_sidecar(resource_dir: Option<&Path>) -> Option<PathBuf> {
    if let Some(root) = resource_dir {
        if let Some(path) = bundled_sidecar_at(root) {
            return Some(path);
        }
    }
    let executable = std::env::current_exe().ok()?;
    bundled_sidecar_at(executable.parent()?)
}

impl SidecarConfig {
    fn from_env(resource_dir: Option<&Path>) -> Self {
        let app_dir = std::env::var_os("WHALEPET_APP_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|| {
                std::env::var_os("APPDATA")
                    .map(PathBuf::from)
                    .unwrap_or_else(std::env::temp_dir)
                    .join("WhalePet")
            });
        let preferred_port = std::env::var("WHALEPET_PORT")
            .ok()
            .and_then(|value| value.parse::<u16>().ok())
            .unwrap_or(18761);

        if let Some(program) = std::env::var_os("WHALEPET_SIDECAR").map(PathBuf::from) {
            return Self {
                program,
                script: None,
                working_dir: None,
                app_dir,
                preferred_port,
            };
        }
        if let Some(program) = find_bundled_sidecar(resource_dir) {
            return Self {
                program,
                script: None,
                working_dir: None,
                app_dir,
                preferred_port,
            };
        }

        let backend_root = std::env::var_os("WHALEPET_BACKEND_ROOT")
            .map(PathBuf::from)
            .unwrap_or_else(|| {
                PathBuf::from(env!("CARGO_MANIFEST_DIR"))
                    .join("..")
                    .join("..")
            });
        let python = std::env::var_os("WHALEPET_PYTHON")
            .map(PathBuf::from)
            .or_else(|| {
                [".venv313", ".venv"]
                    .iter()
                    .map(|name| backend_root.join(name).join("Scripts/python.exe"))
                    .find(|path| path.is_file())
            })
            .or_else(find_uv_python)
            .unwrap_or_else(|| PathBuf::from("python"));
        Self {
            program: python,
            script: Some(backend_root.join("study_sidecar.py")),
            working_dir: Some(backend_root),
            app_dir,
            preferred_port,
        }
    }
}

#[derive(Clone)]
struct SidecarInfo {
    port: u16,
    token: String,
}

struct RunningSidecar {
    child: Child,
    info: SidecarInfo,
}

impl Drop for RunningSidecar {
    fn drop(&mut self) {
        // 主程序退出/重启时一并回收 sidecar，避免在自更新覆盖时锁住 sidecar\_internal。
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

#[derive(Default)]
struct SidecarRuntime {
    running: Option<RunningSidecar>,
    last_error: Option<String>,
}

struct SidecarState {
    config: Mutex<SidecarConfig>,
    runtime: Mutex<SidecarRuntime>,
    // 串行化 sidecar 启动/重启，避免 setup 与前端状态查询并发拉起多个后端。
    start_lock: Mutex<()>,
}

#[derive(Clone)]
struct PetHitState {
    rects: Arc<Mutex<Vec<[f64; 4]>>>,
    running: Arc<AtomicBool>,
}

impl Default for PetHitState {
    fn default() -> Self {
        Self {
            rects: Arc::new(Mutex::new(vec![[
                0.0,
                0.0,
                PET_BASE_WIDTH,
                PET_BASE_HEIGHT,
            ]])),
            running: Arc::new(AtomicBool::new(true)),
        }
    }
}

impl SidecarState {
    fn new(config: SidecarConfig) -> Self {
        Self {
            config: Mutex::new(config),
            runtime: Mutex::new(SidecarRuntime::default()),
            start_lock: Mutex::new(()),
        }
    }
}

#[tauri::command]
fn app_version() -> String {
    env!("CARGO_PKG_VERSION").to_string()
}

fn parse_ready(line: &str) -> Result<SidecarInfo, String> {
    let value: Value = serde_json::from_str(line.trim())
        .map_err(|_| "Python sidecar 返回了无法解析的就绪信息".to_string())?;
    if value.get("ok").and_then(Value::as_bool) != Some(true) {
        let message = value
            .get("err")
            .and_then(Value::as_str)
            .unwrap_or("Python sidecar 启动失败");
        return Err(message.to_string());
    }
    let port = value
        .get("port")
        .and_then(Value::as_u64)
        .filter(|port| *port > 0 && *port <= u16::MAX as u64)
        .ok_or_else(|| "Python sidecar 没有返回有效端口".to_string())? as u16;
    let token = value
        .get("token")
        .and_then(Value::as_str)
        .filter(|token| !token.is_empty())
        .ok_or_else(|| "Python sidecar 没有返回本机 token".to_string())?;
    Ok(SidecarInfo {
        port,
        token: token.to_string(),
    })
}

fn sidecar_error_path(config: &SidecarConfig) -> PathBuf {
    config.app_dir.join("sidecar_start_error.txt")
}

fn record_sidecar_error(config: &SidecarConfig, error: &str) {
    let _ = std::fs::create_dir_all(&config.app_dir);
    let detail = format!(
        "program={}\nscript={:?}\napp_dir={}\nerror={}\n",
        config.program.display(),
        config.script,
        config.app_dir.display(),
        error
    );
    let _ = std::fs::write(sidecar_error_path(config), detail);
}

fn clear_sidecar_error(config: &SidecarConfig) {
    let _ = std::fs::remove_file(sidecar_error_path(config));
}

fn stop_running(running: &mut Option<RunningSidecar>) {
    if let Some(mut running) = running.take() {
        let _ = running.child.kill();
        let _ = running.child.wait();
    }
}

fn start_sidecar(config: &SidecarConfig) -> Result<RunningSidecar, String> {
    let mut command = Command::new(&config.program);
    if let Some(script) = &config.script {
        if !script.is_file() {
            return Err(format!("找不到 Python sidecar：{}", script.display()));
        }
        command.arg("-u").arg(script);
    }
    command
        .arg("--app-dir")
        .arg(&config.app_dir)
        .arg("--preferred-port")
        .arg(config.preferred_port.to_string())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    if let Some(working_dir) = &config.working_dir {
        command.current_dir(working_dir);
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000); // CREATE_NO_WINDOW
    }

    let mut child = command.spawn().map_err(|error| {
        format!(
            "无法启动 Python sidecar（{}）：{error}",
            config.program.display()
        )
    })?;
    let stdout = child
        .stdout
        .take()
        .ok_or_else(|| "无法读取 sidecar 输出".to_string())?;
    let (sender, receiver) = mpsc::channel::<Result<String, String>>();
    thread::spawn(move || {
        let mut reader = BufReader::new(stdout);
        let mut first = String::new();
        match reader.read_line(&mut first) {
            Ok(0) => {
                let _ = sender.send(Err("Python sidecar 未返回就绪信息".to_string()));
            }
            Ok(_) => {
                let _ = sender.send(Ok(first));
            }
            Err(error) => {
                let _ = sender.send(Err(format!("读取 sidecar 输出失败：{error}")));
            }
        }
        // 持续 drain，避免常驻进程的 stdout 管道写满后阻塞。
        let mut rest = String::new();
        loop {
            rest.clear();
            match reader.read_line(&mut rest) {
                Ok(0) | Err(_) => break,
                Ok(_) => {}
            }
        }
    });

    let ready = match receiver.recv_timeout(Duration::from_secs(20)) {
        Ok(Ok(line)) => line,
        Ok(Err(error)) => {
            let _ = child.kill();
            let _ = child.wait();
            return Err(error);
        }
        Err(_) => {
            let _ = child.kill();
            let _ = child.wait();
            return Err("等待 Python sidecar 就绪超时".to_string());
        }
    };
    match parse_ready(&ready) {
        Ok(info) => Ok(RunningSidecar { child, info }),
        Err(error) => {
            let _ = child.kill();
            let _ = child.wait();
            Err(error)
        }
    }
}

fn status_json(state: &SidecarState) -> Value {
    let mut runtime = state
        .runtime
        .lock()
        .unwrap_or_else(|error| error.into_inner());
    let mut exited = None;
    if let Some(running) = runtime.running.as_mut() {
        match running.child.try_wait() {
            Ok(None) => {
                return json!({
                    "ok": true,
                    "port": running.info.port,
                    "token": running.info.token,
                });
            }
            Ok(Some(status)) => exited = Some(format!("Python sidecar 已退出：{status}")),
            Err(error) => exited = Some(format!("检查 Python sidecar 状态失败：{error}")),
        }
    }
    if let Some(error) = exited {
        runtime.running = None;
        runtime.last_error = Some(error);
    }
    json!({
        "ok": false,
        "err": runtime.last_error.clone().unwrap_or_else(|| "Python sidecar 尚未启动".to_string()),
    })
}

fn ensure_sidecar(state: &SidecarState) -> Value {
    let current = status_json(state);
    if current.get("ok") == Some(&json!(true)) {
        return current;
    }
    // 窗口可能早于 setup 完成就发起查询；串行启动，后到的调用直接复用已就绪的后端。
    let _guard = state
        .start_lock
        .lock()
        .unwrap_or_else(|error| error.into_inner());
    let current = status_json(state);
    if current.get("ok") == Some(&json!(true)) {
        return current;
    }
    let config = state
        .config
        .lock()
        .unwrap_or_else(|error| error.into_inner())
        .clone();
    match start_sidecar(&config) {
        Ok(running) => {
            clear_sidecar_error(&config);
            let info = running.info.clone();
            let mut runtime = state
                .runtime
                .lock()
                .unwrap_or_else(|error| error.into_inner());
            runtime.running = Some(running);
            runtime.last_error = None;
            json!({"ok": true, "port": info.port, "token": info.token})
        }
        Err(error) => {
            record_sidecar_error(&config, &error);
            let mut runtime = state
                .runtime
                .lock()
                .unwrap_or_else(|error| error.into_inner());
            runtime.last_error = Some(error.clone());
            json!({"ok": false, "err": error})
        }
    }
}

#[tauri::command]
fn sidecar_status(state: State<'_, SidecarState>) -> Value {
    ensure_sidecar(&state)
}

const PET_BASE_WIDTH: f64 = 220.0;
const PET_BASE_HEIGHT: f64 = 350.0;

fn pet_position_path(app_dir: &Path) -> PathBuf {
    app_dir.join("tauri_pet_state.json")
}

fn read_pet_position(app_dir: &Path) -> Option<(i32, i32)> {
    let raw = std::fs::read_to_string(pet_position_path(app_dir)).ok()?;
    let value: Value = serde_json::from_str(&raw).ok()?;
    Some((
        value.get("x")?.as_i64()? as i32,
        value.get("y")?.as_i64()? as i32,
    ))
}

fn write_pet_position(app_dir: &Path, position: tauri::PhysicalPosition<i32>) {
    let _ = std::fs::create_dir_all(app_dir);
    let body = json!({"x": position.x, "y": position.y}).to_string();
    let _ = std::fs::write(pet_position_path(app_dir), body);
}

fn position_on_any_monitor(window: &tauri::WebviewWindow, x: i32, y: i32) -> bool {
    window
        .available_monitors()
        .map(|monitors| {
            monitors.iter().any(|monitor| {
                let origin = monitor.position();
                let size = monitor.size();
                x >= origin.x
                    && y >= origin.y
                    && x < origin.x + size.width as i32
                    && y < origin.y + size.height as i32
            })
        })
        .unwrap_or(false)
}

fn clamp_pet_position(window: &tauri::WebviewWindow) -> Result<(), String> {
    if let (Ok(position), Ok(size), Ok(Some(monitor))) = (
        window.outer_position(),
        window.outer_size(),
        window.current_monitor(),
    ) {
        let scale = monitor.scale_factor().max(0.01);
        let screen = monitor.size();
        let origin = monitor.position();
        let min_x = origin.x as f64 / scale;
        let min_y = origin.y as f64 / scale;
        let max_x = (min_x + screen.width as f64 / scale - size.width as f64 / scale).max(min_x);
        let max_y = (min_y + screen.height as f64 / scale - size.height as f64 / scale).max(min_y);
        let x = (position.x as f64 / scale).clamp(min_x, max_x);
        let y = (position.y as f64 / scale).clamp(min_y, max_y);
        if (x - position.x as f64 / scale).abs() > 0.5
            || (y - position.y as f64 / scale).abs() > 0.5
        {
            window
                .set_position(tauri::LogicalPosition::new(x, y))
                .map_err(|error| error.to_string())?;
        }
    }
    Ok(())
}

fn place_pet_bottom_right(window: &tauri::WebviewWindow) -> Result<(), String> {
    if let (Ok(Some(monitor)), Ok(size)) = (window.current_monitor(), window.outer_size()) {
        let scale = monitor.scale_factor();
        let screen = monitor.size();
        let origin = monitor.position();
        let x = origin.x as f64 / scale
            + (screen.width as f64 / scale - size.width as f64 / scale - 24.0).max(12.0);
        let y = origin.y as f64 / scale
            + (screen.height as f64 / scale - size.height as f64 / scale - 70.0).max(12.0);
        window
            .set_position(tauri::LogicalPosition::new(x, y))
            .map_err(|error| error.to_string())?;
    }
    Ok(())
}

#[tauri::command]
fn set_pet_layout(app: tauri::AppHandle, scale: f64, collapsed: bool) -> Result<(), String> {
    let window = app
        .get_webview_window("pet")
        .ok_or_else(|| "桌宠窗口不存在".to_string())?;
    let factor = scale.clamp(0.75, 1.5);
    let (width, height) = if collapsed {
        (120.0 * factor, 120.0 * factor)
    } else {
        (PET_BASE_WIDTH * factor, PET_BASE_HEIGHT * factor)
    };
    window
        .set_size(tauri::LogicalSize::new(width, height))
        .map_err(|error| error.to_string())?;
    clamp_pet_position(&window)
}

#[tauri::command]
fn update_app(app: tauri::AppHandle, state: State<'_, SidecarState>, url: String) -> Value {
    let info = status_json(&state);
    if info.get("ok") != Some(&json!(true)) {
        return json!({"ok": false, "err": info.get("err").cloned().unwrap_or(json!("Python sidecar 未连接"))});
    }
    let port = match info.get("port").and_then(|v| v.as_u64()) {
        Some(v) => v as u16,
        None => return json!({"ok": false, "err": "没有 sidecar 端口"}),
    };
    let token = info.get("token").and_then(|v| v.as_str()).unwrap_or("");
    let target = match std::env::current_exe() {
        Ok(p) => p.parent().map(|d| d.to_string_lossy().to_string()).unwrap_or_default(),
        Err(_) => return json!({"ok": false, "err": "读不到程序目录"}),
    };
    let payload = json!({
        "url": url,
        "pid": std::process::id(),
        "target": target,
    }).to_string();
    let req = format!(
        "POST /api/settings/update/install HTTP/1.0\r\nHost: 127.0.0.1:{}\r\n\
         X-Study-Token: {}\r\nContent-Type: application/json\r\nContent-Length: {}\r\n\
         Connection: close\r\n\r\n{}",
        port, token, payload.len(), payload
    );
    let mut stream = match std::net::TcpStream::connect(("127.0.0.1", port)) {
        Ok(s) => s,
        Err(error) => return json!({"ok": false, "err": format!("连不上 sidecar：{}", error)}),
    };
    let _ = stream.set_read_timeout(Some(Duration::from_secs(180)));
    if let Err(error) = stream.write_all(req.as_bytes()) {
        return json!({"ok": false, "err": format!("发送更新请求失败：{}", error)});
    }
    let mut raw = String::new();
    if let Err(error) = BufReader::new(stream).read_to_string(&mut raw) {
        return json!({"ok": false, "err": format!("读取更新结果失败：{}", error)});
    }
    let body = raw.split("\r\n\r\n").nth(1).unwrap_or("").trim();
    let parsed: Value = match serde_json::from_str(body) {
        Ok(v) => v,
        Err(_) => return json!({"ok": false, "err": "更新服务返回了无法解析的结果"}),
    };
    if parsed.get("ok") == Some(&json!(true)) {
        let handle = app.clone();
        thread::spawn(move || {
            thread::sleep(Duration::from_millis(800));
            let _ = handle.exit(0);
        });
    }
    parsed
}

// main / panel / study 这三个隐藏窗口按需创建，避免开机就常驻 3 个 WebView2 渲染进程（约几百 MB 内存）。
const LAZY_WINDOWS: &str = include_str!("../lazy-windows.json");

fn ensure_window(app: &tauri::AppHandle, label: &str) -> Result<tauri::WebviewWindow, String> {
    if let Some(window) = app.get_webview_window(label) {
        return Ok(window);
    }
    let all: Value = serde_json::from_str(LAZY_WINDOWS).map_err(|error| error.to_string())?;
    let spec = all
        .get(label)
        .ok_or_else(|| format!("未知窗口：{}", label))?;
    let url = spec
        .get("url")
        .and_then(|v| v.as_str())
        .unwrap_or("index.html");
    let mut builder = tauri::WebviewWindowBuilder::new(
        app,
        label,
        tauri::WebviewUrl::App(url.into()),
    )
    .title(spec.get("title").and_then(|v| v.as_str()).unwrap_or("糯米"))
    .visible(false);
    if let (Some(w), Some(h)) = (
        spec.get("width").and_then(|v| v.as_f64()),
        spec.get("height").and_then(|v| v.as_f64()),
    ) {
        builder = builder.inner_size(w, h);
    }
    if let (Some(w), Some(h)) = (
        spec.get("minWidth").and_then(|v| v.as_f64()),
        spec.get("minHeight").and_then(|v| v.as_f64()),
    ) {
        builder = builder.min_inner_size(w, h);
    }
    builder = builder
        .resizable(spec.get("resizable").and_then(|v| v.as_bool()).unwrap_or(true))
        .decorations(spec.get("decorations").and_then(|v| v.as_bool()).unwrap_or(true))
        .transparent(spec.get("transparent").and_then(|v| v.as_bool()).unwrap_or(false))
        .always_on_top(spec.get("alwaysOnTop").and_then(|v| v.as_bool()).unwrap_or(false))
        .skip_taskbar(spec.get("skipTaskbar").and_then(|v| v.as_bool()).unwrap_or(false))
        .shadow(spec.get("shadow").and_then(|v| v.as_bool()).unwrap_or(true));
    builder.build().map_err(|error| error.to_string())
}

#[tauri::command]
async fn show_main_window(app: tauri::AppHandle) -> Result<(), String> {
    let window = ensure_window(&app, "main")?;
    window.show().map_err(|error| error.to_string())?;
    window.set_focus().map_err(|error| error.to_string())?;
    Ok(())
}

// 主窗按需创建时页面还没加载完，导航事件会丢；存一份待处理事件，由主窗就绪后主动拉取。
#[derive(Default)]
struct MainPending(Mutex<Option<(String, Option<String>)>>);

#[tauri::command]
async fn main_ready(state: State<'_, MainPending>) -> Result<Value, String> {
    let pending = state
        .0
        .lock()
        .unwrap_or_else(|error| error.into_inner())
        .take();
    Ok(match pending {
        Some((feature, anchor)) => json!({"feature": feature, "anchor": anchor.unwrap_or_default()}),
        None => json!({}),
    })
}

#[tauri::command]
async fn open_main_feature(
    app: tauri::AppHandle,
    state: State<'_, MainPending>,
    feature: String,
    anchor: Option<String>,
) -> Result<(), String> {
    let fresh = app.get_webview_window("main").is_none();
    let window = ensure_window(&app, "main")?;
    window.show().map_err(|error| error.to_string())?;
    window.set_focus().map_err(|error| error.to_string())?;
    if fresh {
        *state
            .0
            .lock()
            .unwrap_or_else(|error| error.into_inner()) = Some((feature.clone(), anchor.clone()));
        let app = app.clone();
        let feature_late = feature.clone();
        let anchor_late = anchor.clone();
        thread::spawn(move || {
            for wait in [700, 1400, 2400] {
                thread::sleep(Duration::from_millis(wait));
                if let Some(win) = app.get_webview_window("main") {
                    let _ = win.emit_to("main", "navigate-feature", feature_late.clone());
                    if let Some(section) = &anchor_late {
                        if !section.is_empty() {
                            let _ = win.emit_to("main", "navigate-anchor", section.clone());
                        }
                    }
                }
            }
        });
        return Ok(());
    }
    window
        .emit_to(window.label(), "navigate-feature", feature)
        .map_err(|error| error.to_string())?;
    if let Some(section) = anchor {
        if !section.is_empty() {
            let _ = window.emit_to(window.label(), "navigate-anchor", section);
        }
    }
    Ok(())
}

#[tauri::command]
async fn open_study(app: tauri::AppHandle) -> Result<(), String> {
    let window = ensure_window(&app, "study")?;
    window.show().map_err(|error| error.to_string())?;
    window.set_focus().map_err(|error| error.to_string())?;
    Ok(())
}

// 首次按需创建窗口时页面还没加载完，事件会丢；存一份待处理事件，等 study 页就绪主动拉取。
#[derive(Default)]
struct StudyPending(Mutex<Option<(String, Value)>>);

#[tauri::command]
async fn study_ready(state: State<'_, StudyPending>) -> Result<Value, String> {
    let pending = state
        .0
        .lock()
        .unwrap_or_else(|error| error.into_inner())
        .take();
    Ok(match pending {
        Some((event, payload)) => json!({"event": event, "payload": payload}),
        None => json!({}),
    })
}

fn emit_to_study_when_ready(
    app: &tauri::AppHandle,
    state: &State<'_, StudyPending>,
    fresh: bool,
    event: &'static str,
    payload: Value,
) {
    if !fresh {
        if let Some(window) = app.get_webview_window("study") {
            let _ = window.emit_to("study", event, payload);
        }
        return;
    }
    *state
        .0
        .lock()
        .unwrap_or_else(|error| error.into_inner()) = Some((event.to_string(), payload.clone()));
    let app = app.clone();
    thread::spawn(move || {
        for wait in [600, 1200, 2000] {
            thread::sleep(Duration::from_millis(wait));
            if let Some(window) = app.get_webview_window("study") {
                let _ = window.emit_to("study", event, payload.clone());
            }
        }
    });
}

#[tauri::command]
async fn open_study_settings(app: tauri::AppHandle, state: State<'_, StudyPending>) -> Result<(), String> {
    let fresh = app.get_webview_window("study").is_none();
    let window = ensure_window(&app, "study")?;
    window.show().map_err(|error| error.to_string())?;
    window.set_focus().map_err(|error| error.to_string())?;
    emit_to_study_when_ready(&app, &state, fresh, "open-study-settings", json!(true));
    Ok(())
}

#[tauri::command]
async fn open_study_view(app: tauri::AppHandle, state: State<'_, StudyPending>, view: String) -> Result<(), String> {
    const ALLOWED: [&str; 9] = [
        "review", "calendar", "todo", "checkin", "history", "mistake", "focus", "plan", "ai",
    ];
    if !ALLOWED.contains(&view.as_str()) {
        return Err(format!("未知的学习平台页面：{}", view));
    }
    let fresh = app.get_webview_window("study").is_none();
    let window = ensure_window(&app, "study")?;
    window.show().map_err(|error| error.to_string())?;
    window.set_focus().map_err(|error| error.to_string())?;
    emit_to_study_when_ready(&app, &state, fresh, "open-study-view", json!(view));
    Ok(())
}

#[tauri::command]
fn open_jwgl_login(app: tauri::AppHandle, url: String) -> Result<String, String> {
    let safe = url.starts_with("https://jwgl.whu.edu.cn/");
    let target = if safe {
        url
    } else {
        "https://jwgl.whu.edu.cn/kbcx/xskbcx_cxXskbcxIndex.html?gnmkdm=N2151&layout=default"
            .to_string()
    };
    let parsed: tauri::Url = target.parse().map_err(|e| format!("教务地址无效：{}", e))?;
    if let Some(win) = app.get_webview_window("jwgl-login") {
        win.navigate(parsed.clone()).map_err(|e| e.to_string())?;
        win.show().map_err(|e| e.to_string())?;
        win.set_focus().map_err(|e| e.to_string())?;
        return Ok(target);
    }
    tauri::WebviewWindowBuilder::new(
        &app,
        "jwgl-login",
        tauri::WebviewUrl::External(parsed),
    )
    .title("武汉大学教务系统 · 登录")
    .inner_size(1180.0, 840.0)
    .resizable(true)
    .build()
    .map_err(|e| e.to_string())?;
    Ok(target)
}

#[tauri::command]
fn jwgl_eval(app: tauri::AppHandle, script: String) -> Result<String, String> {
    let win = app
        .get_webview_window("jwgl-login")
        .ok_or_else(|| "教务登录窗未打开".to_string())?;
    win.eval(&script).map_err(|e| e.to_string())?;
    let title = win.title().map_err(|e| e.to_string())?;
    Ok(title.trim_start_matches("__JWGL__").to_string())
}

#[tauri::command]
fn close_jwgl_login(app: tauri::AppHandle) -> Result<(), String> {
    if let Some(win) = app.get_webview_window("jwgl-login") {
        win.destroy().map_err(|e| e.to_string())?;
    }
    Ok(())
}

#[tauri::command]
fn get_autostart() -> Result<bool, String> {
    #[cfg(target_os = "windows")]
    {
        let output = std::process::Command::new("reg")
            .args([
                "query",
                "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run",
                "/v",
                "WhalePet",
            ])
            .output()
            .map_err(|error| error.to_string())?;
        return Ok(output.status.success());
    }
    #[cfg(not(target_os = "windows"))]
    {
        Ok(false)
    }
}

#[tauri::command]
fn set_autostart(enabled: bool) -> Result<bool, String> {
    #[cfg(target_os = "windows")]
    {
        let key = "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run";
        if enabled {
            let exe = std::env::current_exe().map_err(|error| error.to_string())?;
            let value = format!("\"{}\"", exe.display());
            let status = std::process::Command::new("reg")
                .args(["add", key, "/v", "WhalePet", "/t", "REG_SZ", "/d", &value, "/f"])
                .status()
                .map_err(|error| error.to_string())?;
            return Ok(status.success());
        }
        let _ = std::process::Command::new("reg")
            .args(["delete", key, "/v", "WhalePet", "/f"])
            .status();
        return Ok(false);
    }
    #[cfg(not(target_os = "windows"))]
    {
        let _ = enabled;
        Ok(false)
    }
}

#[tauri::command]
fn set_panel_on_top(app: tauri::AppHandle, enabled: bool) -> Result<(), String> {
    if let Some(window) = app.get_webview_window("panel") {
        window.set_always_on_top(enabled).map_err(|error| error.to_string())?;
    }
    Ok(())
}

#[tauri::command]
fn open_url(url: String) -> Result<(), String> {
    #[cfg(target_os = "windows")]
    {
        std::process::Command::new("cmd")
            .args(["/C", "start", "", &url])
            .status()
            .map_err(|error| error.to_string())?;
        return Ok(());
    }
    #[cfg(not(target_os = "windows"))]
    {
        let _ = url;
        Ok(())
    }
}

#[tauri::command]
fn hide_compact_panel(app: tauri::AppHandle) -> Result<(), String> {
    if let Some(window) = app.get_webview_window("panel") {
        window.hide().map_err(|error| error.to_string())?;
    }
    Ok(())
}

fn toggle_compact_panel_impl(app: &tauri::AppHandle) -> Result<bool, String> {
    let window = ensure_window(app, "panel")?;
    let visible = window.is_visible().map_err(|error| error.to_string())?;
    if visible {
        window.hide().map_err(|error| error.to_string())?;
        Ok(false)
    } else {
        if let Some(pet) = app.get_webview_window("pet") {
            if let (Ok(pos), Ok(size)) = (pet.outer_position(), pet.outer_size()) {
                let (pw, ph) = window
                    .outer_size()
                    .map(|s| (s.width as i32, s.height as i32))
                    .unwrap_or((300, 520));
                let gap = 8i32;
                let mut px = pos.x - pw - gap;
                let py = (pos.y + size.height as i32 - ph).max(0);
                if px < 0 {
                    px = pos.x + size.width as i32 + gap;
                }
                let _ = window.set_position(tauri::PhysicalPosition::new(px, py));
            }
        }
        window.show().map_err(|error| error.to_string())?;
        let _ = window.set_focus();
        Ok(true)
    }
}

#[tauri::command]
async fn toggle_compact_panel(app: tauri::AppHandle) -> Result<bool, String> {
    toggle_compact_panel_impl(&app)
}

#[tauri::command]
fn play_pet_motion(app: tauri::AppHandle, motion: String) -> Result<(), String> {
    if let Some(window) = app.get_webview_window("pet") {
        window
            .emit_to("pet", "play-motion", motion)
            .map_err(|error| error.to_string())?;
    }
    Ok(())
}

#[tauri::command]
fn set_pet_click_through(window: tauri::WebviewWindow, enabled: bool) -> Result<(), String> {
    window
        .set_ignore_cursor_events(enabled)
        .map_err(|error| error.to_string())
}

#[tauri::command]
fn set_pet_hit_rects(state: State<'_, PetHitState>, rects: Vec<[f64; 4]>) {
    if std::env::var_os("WHALEPET_DEBUG_HIT").is_some() {
        let _ = std::fs::write(
            std::env::temp_dir().join("whalepet-hit-rects.txt"),
            format!("{rects:?}"),
        );
    }
    let mut current = state
        .rects
        .lock()
        .unwrap_or_else(|error| error.into_inner());
    *current = rects;
}

fn start_pet_hit_test(window: tauri::WebviewWindow, state: PetHitState) {
    thread::spawn(move || {
        let mut ignored = false;
        while state.running.load(Ordering::Relaxed) {
            thread::sleep(Duration::from_millis(40));
            let cursor = match window.cursor_position() {
                Ok(value) => value,
                Err(_) => continue,
            };
            let position = match window.outer_position() {
                Ok(value) => value,
                Err(_) => continue,
            };
            let size = match window.outer_size() {
                Ok(value) => value,
                Err(_) => continue,
            };
            let scale = window.scale_factor().unwrap_or(1.0).max(0.01);
            let x = (cursor.x - position.x as f64) / scale;
            let y = (cursor.y - position.y as f64) / scale;
            let hit = if x >= 0.0
                && y >= 0.0
                && x <= size.width as f64 / scale
                && y <= size.height as f64 / scale
            {
                let rects = state
                    .rects
                    .lock()
                    .unwrap_or_else(|error| error.into_inner());
                rects.iter().any(|rect| {
                    x >= rect[0] && y >= rect[1] && x <= rect[0] + rect[2] && y <= rect[1] + rect[3]
                })
            } else {
                false
            };
            let want_ignore = !hit;
            if want_ignore != ignored {
                let _ = window.set_ignore_cursor_events(want_ignore);
                if std::env::var_os("WHALEPET_DEBUG_HIT").is_some() {
                    let _ = std::fs::write(
                        std::env::temp_dir().join("whalepet-hit-state.txt"),
                        format!(
                            "cursor={:?} pos={:?} size={:?} scale={} local=({}, {}) hit={} ignore={}",
                            cursor, position, size, scale, x, y, hit, want_ignore
                        ),
                    );
                }
                ignored = want_ignore;
            }
        }
    });
}

#[tauri::command]
fn quit_app(app: tauri::AppHandle) {
    app.exit(0);
}

fn toggle_pet_window_impl(app: &tauri::AppHandle) -> Result<bool, String> {
    let window = app
        .get_webview_window("pet")
        .ok_or_else(|| "桌宠窗口不存在".to_string())?;
    let visible = window.is_visible().map_err(|error| error.to_string())?;
    if visible {
        window.hide().map_err(|error| error.to_string())?;
    } else {
        window.show().map_err(|error| error.to_string())?;
        let _ = window.set_focus();
    }
    Ok(!visible)
}

#[tauri::command]
fn toggle_pet_window(app: tauri::AppHandle) -> Result<bool, String> {
    toggle_pet_window_impl(&app)
}

fn setup_tray(app: &tauri::App) -> tauri::Result<()> {
    let main_item = MenuItem::with_id(app, "show_main", "打开主面板", true, None::<&str>)?;
    let panel_item = MenuItem::with_id(app, "toggle_panel", "打开小蓝单", true, None::<&str>)?;
    let pet_item = MenuItem::with_id(
        app,
        "toggle_pet",
        "显示/隐藏桌宠 (Ctrl+Shift+N)",
        true,
        None::<&str>,
    )?;
    let quit_item = MenuItem::with_id(app, "quit_app", "退出糯米", true, None::<&str>)?;
    let menu = Menu::with_items(app, &[&main_item, &panel_item, &pet_item, &quit_item])?;
    let mut builder = TrayIconBuilder::new()
        .tooltip("糯米")
        .menu(&menu)
        .show_menu_on_left_click(true)
        .on_menu_event(|app, event| match event.id().as_ref() {
            "show_main" => {
                let app = app.clone();
                tauri::async_runtime::spawn(async move { let _ = show_main_window(app).await; });
            }
            "toggle_panel" => {
                let app = app.clone();
                tauri::async_runtime::spawn(async move { let _ = toggle_compact_panel_impl(&app); });
            }
            "toggle_pet" => {
                let _ = toggle_pet_window_impl(app);
            }
            "quit_app" => app.exit(0),
            _ => {}
        });
    if let Some(icon) = app.default_window_icon() {
        builder = builder.icon(icon.clone());
    }
    builder.build(app)?;
    Ok(())
}

#[tauri::command]
fn sidecar_restart(state: State<'_, SidecarState>) -> Value {
    let _guard = state
        .start_lock
        .lock()
        .unwrap_or_else(|error| error.into_inner());
    let config = state
        .config
        .lock()
        .unwrap_or_else(|error| error.into_inner())
        .clone();
    {
        let mut runtime = state
            .runtime
            .lock()
            .unwrap_or_else(|error| error.into_inner());
        stop_running(&mut runtime.running);
        runtime.last_error = None;
    }
    match start_sidecar(&config) {
        Ok(running) => {
            clear_sidecar_error(&config);
            let info = running.info.clone();
            let mut runtime = state
                .runtime
                .lock()
                .unwrap_or_else(|error| error.into_inner());
            runtime.running = Some(running);
            runtime.last_error = None;
            json!({"ok": true, "port": info.port, "token": info.token})
        }
        Err(error) => {
            record_sidecar_error(&config, &error);
            let mut runtime = state
                .runtime
                .lock()
                .unwrap_or_else(|error| error.into_inner());
            runtime.last_error = Some(error.clone());
            json!({"ok": false, "err": error})
        }
    }
}

fn main() {
    let app = tauri::Builder::default()
        .manage(SidecarState::new(SidecarConfig::from_env(None)))
        .manage(PetHitState::default())
        .setup(|app| {
            #[cfg(desktop)]
            {
                use tauri_plugin_global_shortcut::{Code, Modifiers, ShortcutState};
                let shortcut_builder = tauri_plugin_global_shortcut::Builder::new()
                    .with_shortcuts(["ctrl+shift+n"])?
                    .with_handler(|app, shortcut, event| {
                        if event.state == ShortcutState::Pressed
                            && shortcut.matches(Modifiers::CONTROL | Modifiers::SHIFT, Code::KeyN)
                        {
                            let _ = toggle_pet_window_impl(app);
                        }
                    });
                if let Err(error) = app.handle().plugin(shortcut_builder.build()) {
                    eprintln!("global shortcut init failed: {error}");
                }
            }
            let resource_dir = app.path().resource_dir().ok();
            let config = SidecarConfig::from_env(resource_dir.as_deref());
            let state = app.state::<SidecarState>();
            {
                let mut current = state
                    .config
                    .lock()
                    .unwrap_or_else(|error| error.into_inner());
                *current = config.clone();
            }
            if let Some(pet) = app.get_webview_window("pet") {
                if let Some((x, y)) = read_pet_position(&config.app_dir) {
                    if position_on_any_monitor(&pet, x, y) {
                        let _ = pet.set_position(tauri::PhysicalPosition::new(x, y));
                    } else {
                        let _ = place_pet_bottom_right(&pet);
                    }
                } else {
                    let _ = place_pet_bottom_right(&pet);
                }
                let _ = clamp_pet_position(&pet);
                let hit_state = app.state::<PetHitState>().inner().clone();
                start_pet_hit_test(pet, hit_state);
            }
            if let Err(error) = setup_tray(app) {
                eprintln!("tray init failed: {error}");
            }
            let _ = ensure_sidecar(&state);
            // 兼容旧桌面快捷方式：--study 直接打开学习平台，--main 直接打开主面板。
            let args: Vec<String> = std::env::args().collect();
            let target = if args.iter().any(|a| a == "--study") {
                Some("study")
            } else if args.iter().any(|a| a == "--main") {
                Some("main")
            } else {
                None
            };
            if let Some(label) = target {
                if let Ok(win) = ensure_window(app.handle(), label) {
                    let _ = win.show();
                    let _ = win.set_focus();
                }
            }
            Ok(())
        })
        .manage(StudyPending::default())
        .manage(MainPending::default())
        .invoke_handler(tauri::generate_handler![
            main_ready,
            app_version,
            sidecar_status,
            sidecar_restart,
            show_main_window,
            update_app,
            open_main_feature,
            open_study,
            open_study_settings,
            open_study_view,
            study_ready,
            open_jwgl_login,
            jwgl_eval,
            close_jwgl_login,
            get_autostart,
            set_autostart,
            set_panel_on_top,
            open_url,
            hide_compact_panel,
            toggle_compact_panel,
            play_pet_motion,
            toggle_pet_window,
            set_pet_layout,
            set_pet_click_through,
            set_pet_hit_rects,
            quit_app
        ])
        .build(tauri::generate_context!())
        .expect("error while building 糯米");
    app.run(|app, event| {
        if let tauri::RunEvent::WindowEvent {
            label,
            event: tauri::WindowEvent::Moved(position),
            ..
        } = &event
        {
            if label == "pet" {
                let state = app.state::<SidecarState>();
                let app_dir = state
                    .config
                    .lock()
                    .unwrap_or_else(|error| error.into_inner())
                    .app_dir
                    .clone();
                write_pet_position(&app_dir, *position);
            }
        }
        if matches!(
            event,
            tauri::RunEvent::Exit | tauri::RunEvent::ExitRequested { .. }
        ) {
            let state = app.state::<SidecarState>();
            let mut runtime = state
                .runtime
                .lock()
                .unwrap_or_else(|error| error.into_inner());
            stop_running(&mut runtime.running);
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{Read, Write};
    use std::net::{TcpListener, TcpStream};
    use std::time::{SystemTime, UNIX_EPOCH};

    #[test]
    fn pet_position_file_round_trips() {
        let unique = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let dir = std::env::temp_dir().join(format!(
            "whalepet-position-test-{}-{unique}",
            std::process::id()
        ));
        write_pet_position(&dir, tauri::PhysicalPosition::new(120, 340));
        assert_eq!(read_pet_position(&dir), Some((120, 340)));
        let _ = std::fs::remove_dir_all(dir);
    }

    #[test]
    fn ready_parser_accepts_dynamic_port_and_rejects_missing_token() {
        let info = parse_ready(r#"{"ok":true,"port":19002,"token":"secret"}"#).unwrap();
        assert_eq!(info.port, 19002);
        assert_eq!(info.token, "secret");
        assert!(parse_ready(r#"{"ok":true,"port":19002}"#).is_err());
        assert!(parse_ready(r#"{"ok":false,"err":"boom"}"#).is_err());
    }

    fn health_ok(info: &SidecarInfo) -> bool {
        (|| -> std::io::Result<bool> {
            let mut stream = TcpStream::connect(("127.0.0.1", info.port))?;
            stream.set_read_timeout(Some(Duration::from_secs(5)))?;
            let request = format!(
                "GET /api/study/health HTTP/1.0\r\nHost: 127.0.0.1\r\nX-Study-Token: {}\r\n\r\n",
                info.token
            );
            stream.write_all(request.as_bytes())?;
            let mut response = String::new();
            stream.read_to_string(&mut response)?;
            Ok(response.contains(r#""ok": true"#)
                && response.contains(r#""service": "whalepet-study""#))
        })()
        .unwrap_or(false)
    }

    #[test]
    #[ignore = "requires the local Python backend"]
    fn sidecar_process_starts_restarts_and_stops() {
        let backend_root = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("..")
            .join("..");
        let python = std::env::var_os("WHALEPET_PYTHON")
            .map(PathBuf::from)
            .unwrap_or_else(|| backend_root.join(".venv313/Scripts/python.exe"));
        let unique = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let app_dir = std::env::temp_dir().join(format!(
            "whalepet-rust-sidecar-{}-{unique}",
            std::process::id()
        ));
        let port = TcpListener::bind(("127.0.0.1", 0))
            .unwrap()
            .local_addr()
            .unwrap()
            .port();
        let config = SidecarConfig {
            program: python,
            script: Some(backend_root.join("study_sidecar.py")),
            working_dir: Some(backend_root),
            app_dir: app_dir.clone(),
            preferred_port: port,
        };

        let first = start_sidecar(&config).unwrap();
        let first_ok = health_ok(&first.info);
        let mut slot = Some(first);
        stop_running(&mut slot);
        assert!(slot.is_none());

        let second = start_sidecar(&config).unwrap();
        let second_ok = health_ok(&second.info);
        let mut slot = Some(second);
        stop_running(&mut slot);
        assert!(slot.is_none());
        let _ = std::fs::remove_dir_all(app_dir);
        assert!(first_ok, "首次 Python sidecar 健康检查失败");
        assert!(second_ok, "重启 Python sidecar 健康检查失败");
    }
}
