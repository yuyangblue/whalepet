# -*- coding: utf-8 -*-
"""聊天发送 spike 测试：用本地 mock LLM 验证一次真实往返 + 落 chat.db + 边界。"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

os.environ.setdefault("NO_PROXY", "127.0.0.1,localhost")
os.environ.setdefault("no_proxy", "127.0.0.1,localhost")


def _make_server(reply_text):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(length)
            body = json.dumps({
                "choices": [{"message": {"content": reply_text}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8},
            }).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # noqa: D401
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _make_sse_server():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(length)
            body = (
                b'data: {"choices":[{"delta":{"content":"\xe4\xbd\xa0"}}]}\n\n'
                b'data: {"choices":[{"delta":{"content":"\xe5\xa5\xbd"}}]}\n\n'
                b'data: {"usage":{"prompt_tokens":5,"completion_tokens":2,"total_tokens":7}}\n\n'
                b'data: [DONE]\n\n'
            )
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_chat_send_roundtrip_persists_messages(tmp_path):
    from chat.chat_send_hub import ChatSendHub
    from chat.chat_store import ChatStore
    server = _make_server("你好呀，主人")
    port = server.server_address[1]
    try:
        (tmp_path / "data.json").write_text(json.dumps({
            "chatCfg": {"base": f"http://127.0.0.1:{port}", "model": "m", "key": "k"},
        }, ensure_ascii=False), encoding="utf-8")
        hub = ChatSendHub(tmp_path, "secret")
        auth = {"X-Study-Token": "secret"}

        status, _, body = hub.handle(
            "POST", "/api/chat/send", body=json.dumps({"text": "hi"}).encode(), headers=auth)
        data = json.loads(body)
        assert status == 200 and data["ok"] is True
        assert data["reply"] == "你好呀，主人"

        rows = ChatStore(tmp_path / "chat.db").page(limit=10)["rows"]
        assert len(rows) == 2
        assert {row["role"] for row in rows} == {"user", "pet"}
        assert any(row["text"] == "你好呀，主人" for row in rows)
    finally:
        server.shutdown()


def test_chat_send_boundaries_and_no_key(tmp_path):
    from chat.chat_send_hub import ChatSendHub
    (tmp_path / "data.json").write_text(json.dumps({
        "chatCfg": {"base": "http://127.0.0.1:1", "model": "m"},
    }, ensure_ascii=False), encoding="utf-8")
    hub = ChatSendHub(tmp_path, "secret")
    auth = {"X-Study-Token": "secret"}

    assert hub.handle("GET", "/api/chat/send", headers=auth)[0] == 405
    assert hub.handle("POST", "/api/chat/send",
                      body=json.dumps({"text": ""}).encode(), headers=auth)[0] == 400
    assert hub.handle("POST", "/api/chat/send", body=b"xx", headers=auth)[0] == 400
    assert hub.handle("POST", "/api/chat/send",
                      body=json.dumps({"text": "hi"}).encode())[0] == 401
    # 没有 key（data.json 无 key、chatkey.bin 不存在）应提示未配置
    status, _, body = hub.handle("POST", "/api/chat/send",
                                 body=json.dumps({"text": "hi"}).encode(), headers=auth)
    assert status == 400 and json.loads(body)["code"] == "E_NOKEY"


def test_system_injects_persona(tmp_path):
    from chat.chat_send_hub import ChatSendHub
    (tmp_path / "data.json").write_text(json.dumps({
        "persona": {"nick": "小张", "tone": "calm", "cling": 2,
                    "extra": "爱说短句", "aff": {"v": 100}},
        "ctx": {"text": "前情摘要ABC"},
    }, ensure_ascii=False), encoding="utf-8")
    hub = ChatSendHub(tmp_path, "t")
    system = hub._system()
    assert "糯米" in system and "不可变内核" in system
    assert "小张" in system and "平和克制" in system and "常常撒娇" in system
    assert "爱说短句" in system
    assert "好感 100（离不开）" in system
    assert "前情摘要ABC" in system


def test_send_records_usage(tmp_path):
    import datetime
    from chat.chat_send_hub import ChatSendHub
    server = _make_server("好")
    port = server.server_address[1]
    try:
        (tmp_path / "data.json").write_text(json.dumps({
            "chatCfg": {"base": f"http://127.0.0.1:{port}", "model": "m", "key": "k"},
        }, ensure_ascii=False), encoding="utf-8")
        hub = ChatSendHub(tmp_path, "t")
        status, _, _body = hub.handle(
            "POST", "/api/chat/send", body=json.dumps({"text": "hi"}).encode(),
            headers={"X-Study-Token": "t"})
        assert status == 200
        usage = json.loads((tmp_path / "usage.json").read_text(encoding="utf-8"))
        rec = usage["days"][datetime.date.today().isoformat()]
        assert rec["calls"] >= 1 and rec["total"] >= 8
    finally:
        server.shutdown()


def test_stream_roundtrip(tmp_path):
    from chat.chat_send_hub import ChatSendHub
    from chat.chat_store import ChatStore
    server = _make_sse_server()
    port = server.server_address[1]
    try:
        (tmp_path / "data.json").write_text(json.dumps({
            "chatCfg": {"base": f"http://127.0.0.1:{port}", "model": "m", "key": "k"},
        }, ensure_ascii=False), encoding="utf-8")
        hub = ChatSendHub(tmp_path, "t")
        status, ctype, gen = hub.handle(
            "POST", "/api/chat/send/stream",
            body=json.dumps({"text": "hi"}).encode(), headers={"X-Study-Token": "t"})
        assert status == 200 and "ndjson" in ctype
        events = [json.loads(chunk.decode("utf-8").strip()) for chunk in gen if chunk.strip()]
        deltas = [event["delta"] for event in events if "delta" in event]
        done = [event for event in events if event.get("done")]
        assert deltas == ["你", "好"] and done and done[0]["reply"] == "你好"
        assert len(ChatStore(tmp_path / "chat.db").page(limit=5)["rows"]) == 2
    finally:
        server.shutdown()


def _make_recording_sse(seen):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            seen.append(json.loads(self.rfile.read(length)))
            body = (b'data: {"choices":[{"delta":{"content":"\\u597d"}}]}\n\n'
                    b'data: [DONE]\n\n')
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_stream_with_image_multimodal(tmp_path):
    from chat.chat_send_hub import ChatSendHub
    from chat.chat_store import ChatStore
    seen = []
    server = _make_recording_sse(seen)
    port = server.server_address[1]
    try:
        (tmp_path / "data.json").write_text(json.dumps({
            "chatCfg": {"base": f"http://127.0.0.1:{port}", "model": "m", "key": "k"},
        }, ensure_ascii=False), encoding="utf-8")
        hub = ChatSendHub(tmp_path, "t")
        status, _ctype, gen = hub.handle(
            "POST", "/api/chat/send/stream",
            body=json.dumps({"text": "这是什么", "images": ["data:image/png;base64,AAAA"]}).encode(),
            headers={"X-Study-Token": "t"})
        assert status == 200
        events = [json.loads(chunk.decode("utf-8").strip()) for chunk in gen if chunk.strip()]
        assert any(event.get("done") for event in events)
        user = [m for m in seen[0]["messages"] if m["role"] == "user"][-1]
        assert isinstance(user["content"], list)
        assert any(block.get("type") == "image_url" for block in user["content"])
        rows = ChatStore(tmp_path / "chat.db").page(limit=5)["rows"]
        first_user = [row for row in rows if row["role"] == "user"][0]
        assert first_user.get("image") and "data:image" in str(first_user["image"])
    finally:
        server.shutdown()


def _make_tool_server(seen, tool_name, tool_args, final_text):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length))
            seen.append(payload)
            tool_msgs = [m for m in payload.get("messages", []) if m.get("role") == "tool"]
            if not tool_msgs:
                msg = {"content": "", "tool_calls": [{
                    "id": "call1", "type": "function",
                    "function": {"name": tool_name, "arguments": json.dumps(tool_args)},
                }]}
            else:
                msg = {"content": final_text}
            body = json.dumps({
                "choices": [{"message": msg}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8},
            }).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_chat_send_runs_tools_including_checkin(tmp_path):
    from chat.chat_send_hub import ChatSendHub
    from chat.agent_tools import ToolRunner
    from chat.chat_store import ChatStore

    class FakeHost:
        def __init__(self):
            self.calls = []

        def tool_specs(self):
            return [{"type": "function", "function": {
                "name": "px_ai_checkin_run", "description": "立即运行一轮 AI 每日签到",
                "parameters": {"type": "object", "properties": {}}}}]

        def has_tool(self, name):
            return name == "px_ai_checkin_run"

        def call_tool(self, name, args):
            self.calls.append((name, args))
            return {"ok": True, "summary": "签到完成：Trae +50"}

    host = FakeHost()
    seen = []
    server = _make_tool_server(seen, "px_ai_checkin_run", {}, "已经帮你签到了，Trae 领到 50 积分。")
    port = server.server_address[1]
    try:
        (tmp_path / "data.json").write_text(json.dumps({
            "chatCfg": {"base": f"http://127.0.0.1:{port}", "model": "m", "key": "k"},
        }, ensure_ascii=False), encoding="utf-8")
        hub = ChatSendHub(tmp_path, "secret")
        runner = ToolRunner(tmp_path, "secret", plugin_host=host)
        hub.runner = runner
        status, _ctype, body = hub.handle(
            "POST", "/api/chat/send",
            body=json.dumps({"text": "帮我签到"}).encode(),
            headers={"X-Study-Token": "secret"})
        data = json.loads(body)
        assert status == 200 and data["ok"] is True
        assert "签到了" in data["reply"]
        assert data["toolTrace"] == [{"name": "px_ai_checkin_run", "ok": True}]
        assert host.calls == [("px_ai_checkin_run", {})]
        # 第二次请求带了工具规格和 role=tool 回填
        names = {t["function"]["name"] for t in seen[0].get("tools") or []}
        assert "px_ai_checkin_run" in names
        tool_msgs = [m for m in seen[-1]["messages"] if m.get("role") == "tool"]
        assert tool_msgs and "签到完成" in tool_msgs[0]["content"]
        rows = ChatStore(tmp_path / "chat.db").page(limit=10)["rows"]
        assert len(rows) == 2
    finally:
        server.shutdown()
