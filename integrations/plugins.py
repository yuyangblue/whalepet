# -*- coding: utf-8 -*-
"""鲸鱼娘插件宿主（v128）。

思想很简单，跟 DeepSeek harness 那套一样：能力不写死在主体里，而是
一个个带 manifest 的小包，用不用由用户勾选。

一个插件就是一个目录，里面至少两个文件：

    plugins/<id>/plugin.json   {id, name, version, desc, kind, config:[...]}
    plugins/<id>/plugin.py     def setup(ctx): ...

plugin.py 能拿到一个 ctx，用它做三件事：
    ctx.register_tool(name, description, parameters, fn)   # 给模型加一个工具
    ctx.on_reply(fn)                                       # 收到「桌宠说的话」时回调
    ctx.run_http(port, handler)                            # 起一个只监听 127.0.0.1 的 HTTP 口
    ctx.to_pet({...})                                      # 让页面当成有人来信
    ctx.get_cfg() / ctx.set_cfg({...})                     # 自己的配置

宿主负责：扫描目录、按用户勾选加载、把工具并进 AGENT_TOOLS、把网页侧
的 bridge_reply 分派给对应插件。插件崩了只影响它自己。
"""
from __future__ import annotations

import base64
import importlib.util
import json
import re
import shutil
import threading
import time
import traceback
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SETTINGS_NAME = "plugins.json"


def plugin_version_tuple(value):
    nums = re.findall(r"\d+", str(value or "0"))
    nums = [int(x) for x in nums[:4]]
    return tuple(nums + [0] * (4 - len(nums)))

# v200 F6-5：插件可声明的权限。manifest 里的 permissions 必须落在这张表里，
# 单个插件 manifest 写错只影响它自己，主程序照常启动并给可读提示。
KNOWN_PERMS = {
    "tool": "给模型注册工具",
    "reply": "跨渠道回话（QQ/微信等）",
    "http": "起本机 127.0.0.1 HTTP 口",
    "net": "访问外网",
    "exec": "在本机执行子进程/脚本",
    "notify": "推送本地提醒",
    "vision": "把图片交给当前配置的视觉模型识别",
}


def validate_manifest(raw, plugin_dir):
    """校验一份 manifest，返回 (clean:dict, errors:list[str])。

    不抛异常：坏值记进 errors，宿主据此把这个插件标为无效、跳过加载。
    """
    errors = []
    if not isinstance(raw, dict):
        return {}, ["manifest 不是 JSON 对象"]
    clean = dict(raw)
    pid = str(clean.get("id") or plugin_dir.name).strip()
    if not pid:
        errors.append("缺少 id")
    clean["id"] = pid
    entry = str(clean.get("entry") or "plugin.py").strip() or "plugin.py"
    entry_path = plugin_dir / entry
    if not entry_path.is_file():
        errors.append("入口文件不存在：%s" % entry)
    clean["entry"] = entry
    perms = clean.get("permissions")
    if perms is None:
        perms = []
    if not isinstance(perms, list):
        errors.append("permissions 必须是数组")
        perms = []
    clean["permissions"] = [str(p) for p in perms if str(p).strip()]
    for p in clean["permissions"]:
        if p not in KNOWN_PERMS:
            errors.append("未知权限：%s" % p)
    if not clean.get("version"):
        clean["version"] = "1.0"
    return clean, errors


class PluginCtx:
    def __init__(self, host, manifest, plugin_dir):
        self.host = host
        self.id = manifest.get("id") or plugin_dir.name
        self.manifest = manifest
        self.dir = plugin_dir
        self.tools = {}
        self._reply = None
        self._servers = []
        self._ready_hooks = []
        self._ready_fired = False
        self.log = host.log

    # ---- 配置 ----
    def get_cfg(self):
        return dict(self.host.cfg_of(self.id))

    def set_cfg(self, patch):
        return self.host.save_cfg(self.id, patch)

    # ---- 数据目录 / 模型 / 密钥（v284） ----
    @property
    def data_dir(self):
        """插件可写的数据目录（= 主程序存档目录，如 %APPDATA%/WhalePet）。"""
        return Path(self.host.data_dir)

    def chat(self, messages, cfg=None):
        """让插件复用主程序的模型（OpenAI 兼容），密钥不出主进程。

        返回 {'ok': True, 'text': ...} 或 {'ok': False, 'err': ...}。
        """
        fn = getattr(self.host, "chat", None)
        if not callable(fn):
            return {"ok": False, "err": "当前版本没接入模型"}
        try:
            out = fn(messages, cfg=cfg)
            return out if isinstance(out, dict) else {"ok": False, "err": "模型没有返回结果"}
        except Exception as e:  # noqa: BLE001
            self.log("[%s] chat 失败 %r" % (self.id, e))
            return {"ok": False, "err": str(e)[:160]}

    def secret_set(self, key, value):
        return self.host.secret_set(self.id, key, value)

    def secret_get(self, key, default=""):
        return self.host.secret_get(self.id, key, default)

    def secret_has(self, key):
        return self.host.secret_has(self.id, key)

    # ---- 工具 ----
    def register_tool(self, name, description, parameters, fn):
        if not name.startswith("px_"):
            name = "px_" + name
        self.tools[name] = {"spec": {"type": "function", "function": {
            "name": name, "description": description,
            "parameters": parameters or {"type": "object", "properties": {}}}},
            "fn": fn}

    # ---- 收发 ----
    def to_pet(self, payload):
        self.host.to_pet(dict(payload or {}, plugin=self.id))

    def on_reply(self, fn):
        self._reply = fn

    # ---- 页面就绪（v241） ----
    def on_ready(self, fn):
        """页面加载完成、window.__bridgeIn 可用后回调一次。"""
        if callable(fn):
            self._ready_hooks.append(fn)
            if getattr(self.host, "ui_ready", False):
                self._fire_ready()

    def _fire_ready(self):
        if self._ready_fired:
            return
        self._ready_fired = True
        for fn in list(self._ready_hooks):
            try:
                fn()
            except Exception as e:      # noqa: BLE001
                self.log("[%s] ready 回调失败 %r" % (self.id, e))

    def reply(self, to, text):
        if not self._reply:
            return False
        try:
            return bool(self._reply(to, text))
        except Exception as e:      # noqa: BLE001
            self.log("[%s] reply 失败 %r" % (self.id, e))
            return False

    # ---- HTTP ----
    def run_http(self, port, handler, host="127.0.0.1"):
        """在本机起一个小 HTTP 口，handler(path, body:dict) -> dict 作为响应。

        端口被占就顺延 20 个，实际端口写回配置里，界面能看见。
        """
        plugin_ctx = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _body(self):
                n = int(self.headers.get("content-length") or 0)
                raw = self.rfile.read(n) if n else b""
                try:
                    return json.loads(raw.decode("utf-8", "replace")) if raw else {}
                except Exception:
                    return {"_raw": raw.decode("utf-8", "replace")[:500]}

            def do_POST(self):      # noqa: N802
                body = self._body()
                try:
                    out = handler(self.path, body, dict(self.headers)) or {}
                except Exception as e:      # noqa: BLE001
                    traceback.print_exc()
                    out = {"ok": False, "err": str(e)[:160]}
                data = json.dumps(out, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):       # noqa: N802
                self.do_POST()

            def log_message(self, *a):
                pass

        srv = None
        last = None
        for p in range(int(port), int(port) + 20):
            try:
                srv = ThreadingHTTPServer((host, p), H)
                break
            except OSError as e:
                last = e
        if srv is None:
            raise RuntimeError("端口被占：%r" % (last,))
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        self._servers.append(srv)
        plugin_ctx.log("[%s] http on %s:%d" % (self.id, host, srv.server_address[1]))
        return srv.server_address[1]

    def http_post(self, url, body, headers=None, timeout=10):
        req = urllib.request.Request(url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                     method="POST",
                                     headers=dict({"Content-Type": "application/json"},
                                                  **(headers or {})))
        with urllib.request.urlopen(req, timeout=timeout) as r:
            txt = r.read().decode("utf-8", "replace")
            try:
                return json.loads(txt)
            except Exception:
                return {"_text": txt[:300]}

    # ---- 视觉模型 ----
    def vision(self, images, prompt="", max_tokens=900):
        """把本机图片交给当前配置的视觉模型，返回 {'ok': True, 'text': ...}。

        模型地址/密钥由主程序持有，插件只传图片路径和提示词。
        """
        fn = getattr(self.host, "vision", None)
        if not callable(fn):
            return {"ok": False, "summary": "当前版本没有接入视觉模型"}
        try:
            out = fn(images, prompt, max_tokens=max_tokens)
            return out if isinstance(out, dict) else {"ok": False, "summary": "识图没有返回结果"}
        except Exception as e:      # noqa: BLE001
            self.log("[%s] vision 失败 %r" % (self.id, e))
            return {"ok": False, "summary": "识图调用失败：%s" % str(e)[:160]}


class PluginHost:
    def __init__(self, dirs, settings_path, pet_eval=None, log=None, vision=None,
                 chat=None, dpapi_protect=None, dpapi_unprotect=None):
        self.dirs = [Path(d) for d in dirs]
        self.settings_path = Path(settings_path)
        self.pet_eval = pet_eval or (lambda js: None)
        self.log = log or (lambda msg: None)
        self.vision = vision
        self.chat = chat
        self.dpapi_protect = dpapi_protect
        self.dpapi_unprotect = dpapi_unprotect
        self.meta = {}          # id -> manifest
        self.loaded = {}        # id -> ctx
        self.ui_ready = False   # 前端主页面完成初始化后置真（v241）
        self.load_gate = None   # 可选 callable(pid)->bool：False 则拒绝 load（运行时归属/互斥）
        self._lock = threading.RLock()

    @property
    def data_dir(self):
        """插件可写的数据根目录（plugins.json 所在目录 = 主程序存档目录）。"""
        return Path(self.settings_path).parent

    # ---- 配置读写 ----
    def _settings(self):
        try:
            return json.loads(self.settings_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_settings(self, data):
        try:
            self.settings_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.settings_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.settings_path)
        except Exception as e:      # noqa: BLE001
            self.log("[plugins] 保存设置失败 %r" % (e,))

    def cfg_of(self, pid):
        st = self._settings()
        return (st.get("cfg") or {}).get(pid) or {}

    def save_cfg(self, pid, patch):
        st = self._settings()
        cfg = st.setdefault("cfg", {}).setdefault(pid, {})
        for k, v in (patch or {}).items():
            cfg[k] = v
        self._save_settings(st)
        return cfg

    # ---- 通用密钥存储（v284，DPAPI 加密，不进 data.json/plugins.json） ----
    def _secret_file(self):
        return Path(self.settings_path).parent / "plugins_secret.bin"

    @staticmethod
    def _b64_encode(data):
        return b"B64:" + base64.b64encode(data)

    @staticmethod
    def _b64_decode(blob):
        if blob[:4] == b"B64:":
            return base64.b64decode(blob[4:])
        return blob

    def _load_secrets(self):
        p = self._secret_file()
        if not p.exists():
            return {}
        try:
            plain = (self.dpapi_unprotect(p.read_bytes())
                     if self.dpapi_unprotect else self._b64_decode(p.read_bytes()))
            data = json.loads(plain.decode("utf-8", "replace"))
            return data if isinstance(data, dict) else {}
        except Exception as e:  # noqa: BLE001
            self.log("[plugins] 读取密钥失败 %r" % (e,))
            return {}

    def _save_secrets(self, data):
        try:
            p = self._secret_file()
            plain = json.dumps(data, ensure_ascii=False).encode("utf-8")
            blob = self.dpapi_protect(plain) if self.dpapi_protect else self._b64_encode(plain)
            tmp = p.with_suffix(".tmp")
            tmp.write_bytes(blob)
            tmp.replace(p)
        except Exception as e:  # noqa: BLE001
            self.log("[plugins] 保存密钥失败 %r" % (e,))

    def secret_set(self, pid, key, value):
        data = self._load_secrets()
        bucket = data.setdefault(str(pid), {})
        key = str(key)
        if value in (None, ""):
            bucket.pop(key, None)
        else:
            bucket[key] = str(value)
        if not bucket:
            data.pop(str(pid), None)
        self._save_secrets(data)
        return True

    def secret_get(self, pid, key, default=""):
        bucket = self._load_secrets().get(str(pid)) or {}
        val = bucket.get(str(key))
        return str(val) if val not in (None, "") else default

    def secret_has(self, pid, key=None):
        bucket = self._load_secrets().get(str(pid)) or {}
        if key is None:
            return bool(bucket)
        return bool(bucket.get(str(key)))

    def enabled_of(self, pid):
        return bool((self._settings().get("on") or {}).get(pid))

    def set_enabled(self, pid, on):
        st = self._settings()
        st.setdefault("on", {})[pid] = bool(on)
        self._save_settings(st)
        if on:
            self.load(pid)
        else:
            self.unload(pid)
        return self.status()

    # ---- 扫描 ----
    def discover(self):
        self.meta = {}
        # 先扫内置目录（dirs[1]），后扫外部目录（dirs[0]=用户目录），保证外部/seed 升级的版本不被内置旧版覆盖
        for d in reversed(self.dirs):
            if not d.exists():
                continue
            for sub in sorted(d.iterdir()):
                mf = sub / "plugin.json"
                if not mf.is_file():
                    continue
                try:
                    raw = json.loads(mf.read_text(encoding="utf-8"))
                except Exception as e:      # noqa: BLE001
                    self.log("[plugins] 读 %s 失败 %r" % (mf, e))
                    continue
                m, errors = validate_manifest(raw, sub)
                m["_dir"] = sub
                m["_errors"] = errors
                m["_valid"] = not errors
                if errors:
                    self.log("[plugins] %s manifest 不通过：%s" % (m.get("id"), "；".join(errors)))
                self.meta[m["id"]] = m
        return list(self.meta.values())

    def seed(self, src_dir):
        """同步随包内置插件到用户插件目录。

        - 新插件：直接复制；
        - 已安装且版本更旧：先完整备份旧代码，再按文件合并升级；
        - 同版本/更新版本/无法解析版本：不覆盖，避免回退或覆盖用户手改。

        插件配置在独立的 plugins.json，QQ 水位等数据也在数据目录的独立 JSON，
        因此替换插件代码不会带走用户配置和业务数据。
        """
        try:
            src_dir = Path(src_dir)
            if not src_dir.exists():
                return
            dst_root = self.dirs[0]
            dst_root.mkdir(parents=True, exist_ok=True)
            ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")
            for sub in sorted(src_dir.iterdir()):
                src_mf = sub / "plugin.json"
                if not src_mf.is_file():
                    continue
                try:
                    src_meta = json.loads(src_mf.read_text(encoding="utf-8"))
                except Exception:  # noqa: BLE001
                    continue
                pid = str(src_meta.get("id") or sub.name)
                dst = dst_root / sub.name
                dst_mf = dst / "plugin.json"

                if not dst.exists() or not dst_mf.is_file():
                    shutil.copytree(sub, dst, ignore=ignore)
                    self.log("[plugins] 装好 %s" % pid)
                    continue

                try:
                    dst_meta = json.loads(dst_mf.read_text(encoding="utf-8"))
                except Exception:  # noqa: BLE001
                    dst_meta = {}

                src_ver = plugin_version_tuple(src_meta.get("version"))
                dst_ver = plugin_version_tuple(dst_meta.get("version"))
                if src_ver <= dst_ver:
                    continue

                backup_root = self.settings_path.parent / "plugin_backups"
                stamp = time.strftime("%Y%m%d_%H%M%S")
                backup = backup_root / ("%s_%s_%s" % (
                    pid, str(dst_meta.get("version") or "old").replace(".", "_"), stamp))
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(dst, backup, ignore=ignore)
                shutil.copytree(sub, dst, dirs_exist_ok=True, ignore=ignore)
                self.log("[plugins] 升级 %s %s -> %s（旧版备份：%s）" % (
                    pid, dst_meta.get("version") or "?", src_meta.get("version") or "?",
                    backup.name))
        except Exception as e:      # noqa: BLE001
            self.log("[plugins] 铺开内置插件失败 %r" % (e,))

    # ---- 加载 / 卸载 ----
    def load(self, pid):
        with self._lock:
            if self.load_gate is not None and not self.load_gate(pid):
                return None
            if pid in self.loaded or pid not in self.meta:
                return self.loaded.get(pid)
            m = self.meta[pid]
            if not m.get("_valid", True):
                self.log("[plugins] %s 跳过：%s" % (pid, "；".join(m.get("_errors") or [])))
                return None
            py = Path(m["_dir"]) / m.get("entry", "plugin.py")
            if not py.is_file():
                self.log("[plugins] %s 没有 %s" % (pid, py.name))
                return None
            try:
                spec = importlib.util.spec_from_file_location("whale_plugin_" + pid, str(py))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                ctx = PluginCtx(self, m, Path(m["_dir"]))
                setup = getattr(mod, "setup", None)
                if not callable(setup):
                    raise RuntimeError("plugin.py 里没有 setup(ctx)")
                setup(ctx)
                self.loaded[pid] = ctx
                if self.ui_ready:
                    ctx._fire_ready()
                self.log("[plugins] 已加载 %s（%d 个工具）" % (pid, len(ctx.tools)))
                return ctx
            except Exception as e:      # noqa: BLE001
                traceback.print_exc()
                self.log("[plugins] 加载 %s 失败：%r" % (pid, e))
                return None

    def unload(self, pid):
        with self._lock:
            ctx = self.loaded.pop(pid, None)
            if not ctx:
                return
            for srv in ctx._servers:
                try:
                    srv.shutdown()
                    srv.server_close()
                except Exception:
                    pass
            ctx._servers = []
            self.log("[plugins] 已停 %s" % pid)

    def load_enabled(self):
        for pid in list(self.meta):
            if self.enabled_of(pid):
                self.load(pid)

    def mark_ui_ready(self):
        """前端主页面就绪（幂等）：依次触发所有已加载插件的 on_ready 回调。"""
        with self._lock:
            self.ui_ready = True
            ctxs = list(self.loaded.values())
        for ctx in ctxs:
            ctx._fire_ready()
        return len(ctxs)

    def apply_defaults(self):
        """第一次见到某个插件时，按 manifest 的 defaultOn 决定开不开。

        只补「设置里还没有这个 id」的情况——用户手动关掉的，下次不会再被自动打开。
        """
        st = self._settings()
        on = st.setdefault("on", {})
        changed = False
        for pid, m in self.meta.items():
            if pid in on:
                continue
            if m.get("defaultOn"):
                on[pid] = True
                changed = True
        if changed:
            self._save_settings(st)

    # ---- 对外 ----
    def tool_specs(self):
        out = []
        for ctx in self.loaded.values():
            for t in ctx.tools.values():
                out.append(t["spec"])
        return out

    def has_tool(self, name):
        for ctx in self.loaded.values():
            if name in ctx.tools:
                return True
        return False

    def call_tool(self, name, args):
        for ctx in self.loaded.values():
            t = ctx.tools.get(name)
            if not t:
                continue
            try:
                r = t["fn"](args or {})
                if isinstance(r, dict):
                    r.setdefault("ok", True)
                    return r
                return {"ok": True, "summary": str(r)[:200]}
            except Exception as e:      # noqa: BLE001
                traceback.print_exc()
                return {"ok": False, "summary": "插件 %s 出错：%s" % (ctx.id, str(e)[:120])}
        return {"ok": False, "summary": "没有这个工具：%s" % name}

    def to_pet(self, payload):
        try:
            self.pet_eval("window.__bridgeIn && window.__bridgeIn(%s)"
                          % json.dumps(payload, ensure_ascii=False))
            return True
        except Exception as e:      # noqa: BLE001
            self.log("[plugins] 转给页面失败 %r" % (e,))
            return False

    def reply(self, src, to, text):
        ctx = self.loaded.get(src)
        if not ctx:
            return False
        return ctx.reply(to, text)

    def status(self):
        rows = []
        for pid, m in self.meta.items():
            ctx = self.loaded.get(pid)
            ports = []
            for srv in (ctx._servers if ctx else []):
                try:
                    ports.append(srv.server_address[1])
                except Exception:
                    pass
            rows.append({
                "id": pid,
                "name": m.get("name") or pid,
                "desc": m.get("desc") or "",
                "version": m.get("version") or "",
                "kind": m.get("kind") or "tool",
                "permissions": m.get("permissions") or [],
                "valid": bool(m.get("_valid", True)),
                "error": "；".join(m.get("_errors") or []),
                "on": self.enabled_of(pid),
                "loaded": bool(ctx),
                "tools": sorted(ctx.tools) if ctx else [],
                "ports": ports,
                "config": m.get("config") or [],
                "cfg": self.cfg_of(pid),
            })
        groups = {}
        for r in rows:
            groups.setdefault(r["kind"], []).append(r)
        return {"ok": True, "items": rows,
                "onCount": sum(1 for r in rows if r["on"]),
                "loadedCount": sum(1 for r in rows if r["loaded"])}

    def list_public(self):
        return self.status()
