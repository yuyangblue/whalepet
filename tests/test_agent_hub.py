# -*- coding: utf-8 -*-
"""Agent 工具循环测试：mock LLM 返回一次 file_read 工具调用，验证多步循环、工具执行、
结果回填与最终落库（只读工具 M1）。"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

os.environ.setdefault("NO_PROXY", "127.0.0.1,localhost")
os.environ.setdefault("no_proxy", "127.0.0.1,localhost")


def _make_tool_server(seen):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length))
            seen.append(payload)
            user_tool_msgs = [m for m in payload.get("messages", []) if m.get("role") == "tool"]
            if not user_tool_msgs:
                body = json.dumps({
                    "choices": [{"message": {"content": "", "tool_calls": [{
                        "id": "call1", "type": "function",
                        "function": {"name": "file_read", "arguments": json.dumps({"path": "note.txt"})},
                    }]}}],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
                }).encode("utf-8")
            else:
                body = json.dumps({
                    "choices": [{"message": {"content": "文件里写着 hello 世界"}}],
                    "usage": {"prompt_tokens": 6, "completion_tokens": 3, "total_tokens": 9},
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


def test_agent_tool_loop(tmp_path):
    from chat.chat_send_hub import ChatSendHub
    from chat.agent_tools import ToolRunner
    from chat.agent_hub import AgentHub
    from chat.chat_store import ChatStore
    (tmp_path / "note.txt").write_text("hello 世界", encoding="utf-8")
    (tmp_path / "files.json").write_text(json.dumps({"roots": [str(tmp_path)]}), encoding="utf-8")
    seen = []
    server = _make_tool_server(seen)
    port = server.server_address[1]
    try:
        (tmp_path / "data.json").write_text(json.dumps({
            "chatCfg": {"base": f"http://127.0.0.1:{port}", "model": "m", "key": "k"},
        }, ensure_ascii=False), encoding="utf-8")
        send = ChatSendHub(tmp_path, "t")
        runner = ToolRunner(tmp_path, "t")
        agent = AgentHub(tmp_path, "t", runner, send)
        status, _ctype, body = agent.handle(
            "POST", "/api/agent/chat",
            body=json.dumps({"text": "读 note.txt 看看"}).encode(),
            headers={"X-Study-Token": "t"})
        data = json.loads(body)
        assert status == 200 and data["ok"] is True
        assert data["reply"].startswith("文件里")
        assert data["toolTrace"] and data["toolTrace"][0]["name"] == "file_read"
        assert data["toolTrace"][0]["ok"] is True
        # 第二次请求应带上 role=tool 的回填内容（含文件正文）
        second = seen[-1]["messages"]
        tool_msgs = [m for m in second if m.get("role") == "tool"]
        assert tool_msgs and "hello 世界" in tool_msgs[0]["content"]
        rows = ChatStore(tmp_path / "chat.db").page(limit=5)["rows"]
        assert len(rows) == 2
    finally:
        server.shutdown()


def test_tool_runner_specs_and_unknown(tmp_path):
    from chat.agent_tools import ToolRunner
    runner = ToolRunner(tmp_path, "t")
    names = {spec["function"]["name"] for spec in runner.specs()}
    assert {"file_read", "dir_list", "todo_list", "web_fetch", "pet_state"} <= names
    assert runner.has("file_read") and runner.has("todo_add") and not runner.has("shell_run")
    res = runner.run("unknown_tool", {})
    assert res["ok"] is False


def test_agent_stream_loop(tmp_path):
    from chat.chat_send_hub import ChatSendHub
    from chat.agent_tools import ToolRunner
    from chat.agent_hub import AgentHub
    from chat.chat_store import ChatStore
    (tmp_path / "note.txt").write_text("hello 世界", encoding="utf-8")
    (tmp_path / "files.json").write_text(json.dumps({"roots": [str(tmp_path)]}), encoding="utf-8")
    seen = []
    server = _make_tool_server(seen)
    port = server.server_address[1]
    try:
        (tmp_path / "data.json").write_text(json.dumps({
            "chatCfg": {"base": f"http://127.0.0.1:{port}", "model": "m", "key": "k"},
        }, ensure_ascii=False), encoding="utf-8")
        send = ChatSendHub(tmp_path, "t")
        runner = ToolRunner(tmp_path, "t")
        agent = AgentHub(tmp_path, "t", runner, send)
        status, ctype, gen = agent.handle(
            "POST", "/api/agent/chat/stream",
            body=json.dumps({"text": "读 note.txt"}).encode(),
            headers={"X-Study-Token": "t"})
        assert status == 200 and "ndjson" in ctype
        events = [json.loads(chunk.decode("utf-8").strip()) for chunk in gen if chunk.strip()]
        assert any(event.get("tool") == "file_read" for event in events)
        assert any("delta" in event for event in events)
        done = [event for event in events if event.get("done")]
        assert done and done[0]["reply"].startswith("文件里")
        assert len(ChatStore(tmp_path / "chat.db").page(limit=5)["rows"]) == 2
    finally:
        server.shutdown()
