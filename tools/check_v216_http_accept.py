# -*- coding: utf-8 -*-
"""v216 真机级集成验收（不连真实 QQ、不写真实 APPDATA、不起 GUI）。

- 起一个 mock OneBot HTTP 服务充当 LLBot:3000，记录所有外发 action；
- 用标准库 HTTP 宿主加载真实 plugins/qq/plugin.py，事件经真实 HTTP POST 进入；
- 验证：群免打扰静默 / @我穿透 / 私聊不受影响 / qq_send 真正构造 send_group_msg /
  qq_history 走 get_group_msg_history。
发送目标是 mock，不会产生任何真实 QQ 消息。
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "qq" / "plugin.py"
SELF = "3447546178"

spec = importlib.util.spec_from_file_location("qq_plugin_http_accept", PLUGIN)
qq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qq)

RECEIVED = []


def make_onebot_server():
    class H(BaseHTTPRequestHandler):
        def log_message(self, *_a):
            pass

        def do_POST(self):
            n = int(self.headers.get("Content-Length", "0") or 0)
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                body = {}
            action = self.path.strip("/")
            RECEIVED.append((action, body))
            if action == "get_login_info":
                data = {"nickname": "yy", "user_id": int(SELF)}
            elif action == "get_cookies":
                data = {"cookies": "skey=x; p_skey=y", "bkn": "1262634842"}
            elif action == "get_group_list":
                data = []
            elif action == "get_group_msg_history":
                data = {"messages": [
                    {"user_id": 1, "sender": {"card": "blue."},
                     "raw_message": "在吗",
                     "message": [{"type": "text", "data": {"text": "在吗"}}]},
                ]}
            else:
                data = {"message_id": "mock-msg-id"}
            raw = json.dumps({"status": "ok", "retcode": 0, "data": data}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


class HttpHost:
    def __init__(self, cfg):
        self.cfg = cfg
        self.pets = []
        self.tools = {}
        self.httpd = None
        self.port = None

    def get_cfg(self):
        return self.cfg

    def set_cfg(self, patch):
        self.cfg.update(patch)

    def http_post(self, url, params=None, headers=None, timeout=10):
        data = json.dumps(params or {}).encode("utf-8")
        req = urllib.request.Request(url, data=data,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)

    def run_http(self, _port, handler):
        host = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *_a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length", "0") or 0)
                try:
                    ev = json.loads(self.rfile.read(n) or b"{}")
                except Exception:
                    ev = {}
                out = handler(self.path, ev, {}) or {}
                raw = json.dumps(out, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_port
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return self.port

    def on_reply(self, _fn):
        pass

    def register_tool(self, name, *_a):
        self.tools[name] = _a[-1]

    def to_pet(self, payload):
        self.pets.append(payload)


def post_event(port, ev):
    data = json.dumps(ev, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request("http://127.0.0.1:%d/onebot" % port, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.load(r)


def group_event(text="大家好", gid=1140632304, at_me=False, at_all=False,
                message_type="group"):
    segs = []
    if at_me:
        segs.append({"type": "at", "data": {"qq": SELF}})
    if at_all:
        segs.append({"type": "at", "data": {"qq": "all"}})
    segs.append({"type": "text", "data": {"text": text}})
    return {"post_type": "message", "message_type": message_type,
            "group_id": gid, "user_id": 2730121679, "self_id": int(SELF),
            "message": segs, "raw_message": text,
            "sender": {"nickname": "Jowls", "card": "Jowls"}}


def main():
    onebot = make_onebot_server()
    cfg = {"api": "http://127.0.0.1:%d" % onebot.server_port,
           "readOnly": False, "hideSend": False, "autoReply": False,
           "muteAllGroups": True, "muteAtAllBypass": False}
    host = HttpHost(cfg)
    qq.setup(host)
    time.sleep(0.3)
    assert host.port, "插件事件 HTTP 未起"

    # 1) 全局免打扰：普通群消息走真实 HTTP 被静默
    r = post_event(host.port, group_event(text="闲聊"))
    assert r.get("skip") == "group-muted", r
    assert host.pets == [], "静默消息不应 to_pet"

    # 2) @我穿透
    r = post_event(host.port, group_event(text="在吗", at_me=True))
    assert r.get("ok"), r
    assert len(host.pets) == 1 and host.pets[0].get("atMe") is True

    # 3) 私聊不受群免打扰影响
    r = post_event(host.port, group_event(message_type="private", gid=0))
    assert r.get("ok") and host.pets[-1]["group"] is False

    # 4) 发送工具 -> 真实 HTTP 调用链 -> mock 协议端应收到 send_group_msg
    send_fn = host.tools.get("qq_send")
    assert send_fn, "非只读模式应注册 qq_send"
    out = send_fn({"to": "1140632304", "text": "【v216自动化验收】mock 发送",
                   "group": "true"})
    assert out.get("ok") is True, out
    time.sleep(0.2)
    sends = [b for a, b in RECEIVED if a == "send_group_msg"]
    assert sends, "mock 未收到 send_group_msg"
    assert str(sends[-1].get("group_id")) == "1140632304"
    assert "v216" in str(sends[-1].get("message"))

    # 5) 主动读历史 -> get_group_msg_history
    hist_fn = host.tools.get("qq_history")
    assert hist_fn
    hout = hist_fn({"kind": "group", "id": "1140632304", "count": 5})
    assert hout.get("ok") and "在吗" in hout.get("summary", ""), hout
    assert any(a == "get_group_msg_history" for a, _ in RECEIVED)

    # 6) 状态文案带免打扰说明
    sout = host.tools["qq_status"]({})
    assert sout.get("ok") and "免打扰" in sout["summary"]

    host.httpd.shutdown()
    onebot.shutdown()
    print("V216_HTTP_ACCEPT_OK: 静默/@穿透/私聊/发送构造/历史/状态 全部通过（mock，无真实QQ消息）")


if __name__ == "__main__":
    main()
