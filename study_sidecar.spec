# -*- mode: python ; coding: utf-8 -*-
"""糯米 Python sidecar 的 onedir 打包配置。

只包含学习后端依赖，不打包 pywebview、桌宠 UI 和插件运行库。
onedir 没有单文件启动器父子链，Tauri 能可靠监控并回收真实进程。
console=True 是为了让 Tauri 通过 stdout 读取端口/token 就绪握手；
Tauri 启动时使用 CREATE_NO_WINDOW 隐藏控制台。
"""
import os
from pathlib import Path

BASE = Path(os.path.abspath(SPECPATH))


def _plugin_manifest_datas():
    """收集插件目录下的清单、入口与随附子包（如 checkin 的 ai_checkin 与 Crypto）。"""
    root = BASE / "plugins"
    if not root.is_dir():
        return []
    rows = []
    for sub in sorted(root.iterdir()):
        if not sub.is_dir():
            continue
        manifest = sub / "plugin.json"
        if not manifest.is_file():
            continue
        for path in sorted(sub.rglob("*")):
            if not path.is_file():
                continue
            if "__pycache__" in path.parts or path.suffix.lower() in (".pyc", ".pyo"):
                continue
            rel_dir = path.relative_to(sub).parent.as_posix()
            dest = "plugins/" + sub.name + ("" if rel_dir == "." else "/" + rel_dir)
            rows.append((str(path), dest))
    return rows


def _pet_asset_datas():
    """只带桌宠状态页需要的模型清单与提示音，不带 Live2D 运行资源。"""
    rows = []
    manifest = BASE / "assets" / "model" / "manifest.json"
    if manifest.is_file():
        rows.append((str(manifest), "assets/model"))
    for wav in sorted((BASE / "assets" / "sound").glob("*.wav")):
        rows.append((str(wav), "assets/sound"))
    return rows


a = Analysis(
    [str(BASE / "study_sidecar.py")],
    pathex=[str(BASE)],
    binaries=[],
    datas=_plugin_manifest_datas() + _pet_asset_datas(),
    hiddenimports=[
        "chat.chat_store",
        "chat.chat_hub",
        "chat.chat_send_hub",
        "chat.agent_tools",
        "chat.agent_hub",
        "core.doc_read",
        "core.dpapi",
        "core.file_lock",
        "core.local_api",
        "core.updater",
        "core.tauri_updater",
        "core.diagnostics",
        "core.export_all",
        "integrations.pet_hub",
        "integrations.plugins",
        "integrations.plugins_hub",
        "integrations.plugins_runtime",
        "domain.domain_common",
        "domain.domain_store",
        "domain.domain_service",
        "domain.todo_ops",
        "domain.focus_ops",
        "domain.checkin_ops",
        "domain.mistake_ops",
        "domain.review_ops",
        "domain.course_ops",
        "domain.goal_ops",
        "domain.schedule_ops",
        "domain.daylog_ops",
        "domain.sprint_ops",
        "domain.diary_ops",
        "domain.plan_ops",
        "domain.memory_ops",
        "domain.persona_ops",
        "domain.misc_ops",
        "integrations.jwgl_hub",
        "domain.study_hub",
        "domain.study_query",
        "domain.study_registry",
        "app.study_platform",
        "core.static_server",
        "html",
        "html.parser",
        "email",
        "email.header",
        "email.utils",
        "imaplib",
        "csv",
        "fnmatch",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter", "unittest", "pydoc_data", "test",
        "webview", "pythonnet", "clr", "pystray", "PIL",
        "pypdf", "websocket", "Crypto", "numpy", "scipy",
        "pandas", "matplotlib", "pytest",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="whalepet-sidecar",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="whalepet-sidecar",
)
