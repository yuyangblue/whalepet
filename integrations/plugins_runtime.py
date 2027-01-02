# -*- coding: utf-8 -*-
"""sidecar 插件运行时装配（M2 首步）。

把旧应用的 plugins.PluginHost 搬进无窗口 sidecar：
- `pet_eval` 用 no-op（推送链路留 M4 改事件）；
- 只 `discover + apply_defaults + load_enabled`，**不 mark_ui_ready**，因此插件的
  `on_ready` 后台线程/网络连接不会启动——只执行 `setup(ctx)` 注册工具/能力，安全无副作用；
- 依赖 PyInstaller 打包时把 `plugins.py` 与各 `plugin.py` 收进来（见 study_sidecar.spec）。
"""
from __future__ import annotations

import os
import threading
import time
import traceback
from collections import deque
from pathlib import Path

from core import dpapi
from integrations import plugins
from core.event_bus import parse_bridge_js
from app.study_platform import BASE

DEFAULT_READY_PLUGINS = ["mail", "checkin"]


def _resolve_ready_plugins(env_value=None):
    """要 fire ready（启动后台线程）的插件白名单：
    env 未设置(None) → 默认 ['mail', 'checkin']；env 为空串 → []（全关）；否则按逗号分隔。"""
    if env_value is None:
        env_value = os.environ.get("WHALEPET_READY_PLUGINS")
    if env_value is None:
        return list(DEFAULT_READY_PLUGINS)
    if not str(env_value).strip():
        return []
    return [part.strip() for part in str(env_value).split(",") if part.strip()]


def create_plugin_host(app_dir, event_bus=None, ready_plugins=None, on_qq_message=None, chat=None):
    settings = Path(app_dir) / "plugins.json"

    def _pet_eval(js):
        payload = parse_bridge_js(js)
        if payload is None:
            return None
        if event_bus is not None:
            event_bus.emit(payload)
        # 收→Agent→回：QQ 收到消息且允许回复时，异步交给自动回复回调，避免阻塞上报响应线程
        if (on_qq_message is not None and isinstance(payload, dict)
                and payload.get("src") == "qq" and payload.get("reply")):
            try:
                threading.Thread(target=on_qq_message, args=(dict(payload),), daemon=True).start()
            except Exception:  # noqa: BLE001
                pass
        return None

    log_tail = deque(maxlen=120)

    def _log(_msg):
        text = " ".join(str(_msg or "").split())
        if text:
            log_tail.append({"at": int(time.time()), "msg": text[:400]})

    host = plugins.PluginHost(
        [str(BASE / "plugins")],
        settings,
        pet_eval=_pet_eval,
        log=_log,
        chat=chat,
        dpapi_protect=dpapi.protect,
        dpapi_unprotect=dpapi.unprotect,
    )
    # 插件运行日志给插件页展示（最近错误/动态），避免出错只沉在日志文件里
    host.log_tail = log_tail
    _owner = str(os.environ.get("WHALEPET_RUNTIME_OWNER") or "").strip().lower()

    def _load_gate(pid):
        # QQ 上报口/登录只允许一个运行时归属：owner 为空或为本侧车(tauri/sidecar/whale)才接管 qq，
        # 设成 legacy 等其它值可让本 sidecar 主动让位旧应用，避免双跑抢位/双登录。
        if pid != "qq":
            return True
        return _owner in ("", "tauri", "sidecar", "whale")

    host.load_gate = _load_gate
    try:
        host.discover()
        host.apply_defaults()
        host.load_enabled()
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    if ready_plugins is None:
        ready_plugins = _resolve_ready_plugins()
    for pid in ready_plugins:
        ctx = host.loaded.get(pid)
        if ctx is not None:
            try:
                ctx._fire_ready()
            except Exception:  # noqa: BLE001
                traceback.print_exc()
    return host
