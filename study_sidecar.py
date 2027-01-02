# -*- coding: utf-8 -*-
"""糯米 Tauri 壳的无窗口 Python sidecar；只启动本机 HTTP 后端。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import sys
import threading
from pathlib import Path

from core.event_bus import EventBus

from chat.bg_agent import BgAgent
from chat.mindtidy import MindTidy
from chat.agent_hub import AgentHub
from chat.agent_tools import ToolRunner
from chat.chat_hub import ChatHub
from chat.chat_send_hub import ChatSendHub
from integrations.pet_hub import PetHub
from integrations.plugins_hub import PluginsHub
from integrations.plugins_runtime import create_plugin_host
from integrations.jwgl_hub import JwglHub
from integrations.qq_hub import QqHub
from app.settings_hub import SettingsHub
from core.version import APP_VERSION
from app.study_platform import BASE, create_study_hub
from core import static_server

def main(argv=None):
    # Windows 管道默认可能沿用控制台代码页；Tauri 固定按 UTF-8 读取握手。
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

    parser = argparse.ArgumentParser(description="糯米无窗口学习后端")
    parser.add_argument("--app-dir", required=True, help="共享 domain.db 所在目录")
    parser.add_argument("--preferred-port", type=int, default=18761)
    args = parser.parse_args(argv)

    stop = threading.Event()
    for name in ("SIGINT", "SIGTERM"):
        sig = getattr(signal, name, None)
        if sig is not None:
            try:
                signal.signal(sig, lambda *_: stop.set())
            except (ValueError, OSError):
                pass

    try:
        app_dir = Path(args.app_dir).resolve()
        store, svc, hub = create_study_hub(app_dir)
        chat_hub = ChatHub(app_dir, hub.token)
        chat_send_hub = ChatSendHub(app_dir, hub.token)
        plugins_hub = PluginsHub(app_dir, hub.token, [BASE / "plugins"])
        pet_hub = PetHub(app_dir, hub.token, BASE / "assets" / "model")
        settings_hub = SettingsHub(app_dir, hub.token, service=svc,
                                   domain_store=store, chat_store=chat_hub.store,
                                   version=APP_VERSION)
        qq_hub = QqHub(app_dir, hub.token)
        event_bus = EventBus()
        holder = {}

        def _gen_qq_reply(text):
            try:
                base, model, key = chat_send_hub._cfg()
                if not key:
                    return ""
                system = chat_send_hub._system(text)
                data = chat_send_hub._post(
                    base + "/chat/completions", key,
                    {"model": model,
                     "messages": [{"role": "system", "content": system},
                                  {"role": "user", "content": text}],
                     "stream": False}, timeout=45)
                return str(data["choices"][0]["message"]["content"] or "").strip()[:300]
            except Exception:  # noqa: BLE001
                return ""

        def _qq_autoreply(payload):
            try:
                text = str(payload.get("text") or "").strip()
                if not text:
                    return
                grp = bool(payload.get("group"))
                to = {"type": "group" if grp else "private",
                      "id": str(payload.get("groupId") if grp else (payload.get("from") or payload.get("userId") or ""))}
                reply = _gen_qq_reply(text)
                host = holder.get("host")
                if reply and host is not None:
                    host.reply("qq", to, reply)
            except Exception:  # noqa: BLE001
                pass

        def _plugin_chat(messages, cfg=None):
            """插件复用主聊天模型（邮件判断等）；返回 {'ok': True, 'text': ...}。"""
            try:
                base, model, key = chat_send_hub._cfg()
                override = cfg if isinstance(cfg, dict) else {}
                base = str(override.get("base") or base).rstrip("/")
                model = str(override.get("model") or model)
                key = str(override.get("key") or key)
                if not key:
                    return {"ok": False, "err": "还没配置聊天密钥"}
                data = chat_send_hub._post(
                    base + "/chat/completions", key,
                    {"model": model, "messages": messages, "stream": False}, timeout=30)
                text = str(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
                if not text:
                    return {"ok": False, "err": "模型没有返回内容"}
                return {"ok": True, "text": text}
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "err": str(e)[:160]}

        plugin_host = create_plugin_host(app_dir, event_bus, on_qq_message=_qq_autoreply, chat=_plugin_chat)
        holder["host"] = plugin_host
        plugins_hub.host = plugin_host
        tool_runner = ToolRunner(app_dir, hub.token, study_hub=hub, pet_hub=pet_hub, plugin_host=plugin_host)
        # 桌宠快捷聊天（/api/chat/send）与主聊天共用同一套工具，保证签到等工具可用。
        chat_send_hub.runner = tool_runner
        agent_hub = AgentHub(app_dir, hub.token, tool_runner, chat_send_hub, event_bus=event_bus)
        bg_agent = BgAgent(app_dir, event_bus, chat_send_hub, study_hub=hub)
        chat_send_hub.on_user_text = bg_agent.on_user_message
        agent_hub.on_user_text = bg_agent.on_user_message
        agent_hub.bg_agent = bg_agent
        bg_agent.start()
        mindtidy = MindTidy(app_dir, chat_send_hub)
        agent_hub.mindtidy = mindtidy
        mindtidy.start()

        jwgl_hub = JwglHub(hub)

        def handle_api(method, path, body=b"", headers=None, query=None):
            path_only = str(path or "").split("?", 1)[0]
            if path_only.startswith("/api/study/jwgl/"):
                return jwgl_hub.handle(method, path, body, headers, query)
            if path_only.startswith("/api/agent/"):
                return agent_hub.handle(method, path, body, headers, query)
            if path_only == "/api/chat/send" or path_only.startswith("/api/chat/send/"):
                return chat_send_hub.handle(method, path, body, headers, query)
            if path_only.startswith("/api/chat/"):
                return chat_hub.handle(method, path, body, headers, query)
            if path_only.startswith("/api/plugins/"):
                return plugins_hub.handle(method, path, body, headers, query)
            if path_only.startswith("/api/pet/"):
                return pet_hub.handle(method, path, body, headers, query)
            if path_only.startswith("/api/settings/"):
                return settings_hub.handle(method, path, body, headers, query)
            if path_only.startswith("/api/qq/"):
                return qq_hub.handle(method, path, body, headers, query)
            return hub.handle(method, path, body, headers, query)

        readonly_token = hashlib.sha256(("ro:" + str(hub.token)).encode("utf-8")).hexdigest()[:32]
        port = static_server.start_local_server(
            BASE, api_handler=handle_api, preferred_port=args.preferred_port,
            api_prefixes=("/api/study/", "/api/chat/", "/api/plugins/", "/api/pet/", "/api/agent/", "/api/settings/", "/api/qq/"),
            readonly_token=readonly_token, api_token=hub.token)
        hub.port = port
        ready = {
            "ok": True,
            "pid": os.getpid(),
            "port": port,
            "token": hub.token,
            "readonly_token": readonly_token,
            "app_dir": str(app_dir),
        }
        print(json.dumps(ready, ensure_ascii=True), flush=True)
        stop.wait()
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "err": str(exc)[:240]}, ensure_ascii=True), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
