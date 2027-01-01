# -*- coding: utf-8 -*-
"""QQ 消费链路离线回归：本地 stub OneBot，向 QQ 上报口 POST post_type=message，
验证「收 → event_bus 事件 → reply → OneBot send_private_msg」整条链路（不改核心）。"""
import json
import socket
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from integrations import plugins_runtime


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _make_onebot(recorder):
    class H(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b"{}"
            try:
                body = json.loads(raw or b"{}")
            except Exception:
                body = {}
            recorder.append({"path": self.path, "body": body})
            out = json.dumps({"status": "ok", "retcode": 0, "data": {}}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass

    port = _free_port()
    srv = HTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port


def test_qq_receive_and_reply(tmp_path):
    from core.event_bus import EventBus
    recorder = []
    ob_srv, ob_port = _make_onebot(recorder)
    host = None
    try:
        # 显式指定空闲端口：填 0 会回退到默认 8720，和正在运行的 sidecar 撞车
        qq_port_cfg = _free_port()
        (tmp_path / "plugins.json").write_text(json.dumps({
            "on": {"qq": True},
            "cfg": {"qq": {"port": qq_port_cfg, "api": "http://127.0.0.1:%d" % ob_port,
                           "token": "", "readOnly": False, "autoReply": True, "allow": ""}},
        }, ensure_ascii=False), encoding="utf-8")

        bus = EventBus()
        host = plugins_runtime.create_plugin_host(tmp_path, bus, ready_plugins=[])
        ctx = host.loaded.get("qq")
        assert ctx is not None and ctx._servers, "qq 应已加载并起上报口"
        qq_port = ctx._servers[0].server_address[1]

        ev = {"post_type": "message", "message_type": "private", "user_id": 12345,
              "self_id": 999, "message": "你好呀", "raw_message": "你好呀",
              "sender": {"nickname": "测试"}, "time": 0, "message_id": 1}
        req = urllib.request.Request(
            "http://127.0.0.1:%d/" % qq_port,
            data=json.dumps(ev, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=5) as resp:
            assert resp.status == 200

        # 上报口的响应可能先于事件入队返回，轮询等一下总线
        deadline = time.time() + 3
        qq_events = []
        while time.time() < deadline:
            events = bus.poll()
            qq_events = [e for e in events if isinstance(e, dict) and e.get("src") == "qq"]
            if qq_events:
                break
            time.sleep(0.05)
        assert qq_events and qq_events[0].get("text") == "你好呀", events

        ok = ctx.reply({"type": "private", "id": "12345"}, "收到啦")
        assert ok is True
        sends = [r for r in recorder if r["path"].endswith("send_private_msg")]
        assert sends and str(sends[-1]["body"].get("user_id")) == "12345", recorder
        assert sends[-1]["body"].get("message") == "收到啦", sends[-1]
    finally:
        ob_srv.shutdown()
        if host is not None:
            try:
                host.unload("qq")
            except Exception:
                pass
