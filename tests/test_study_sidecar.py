# -*- coding: utf-8 -*-
import json
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from conftest import make_op
from domain import study_hub


ROOT = Path(__file__).resolve().parents[1]


def _get_json(port, path, token=""):
    headers = {"X-Study-Token": token} if token else {}
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), headers=headers)
    with urllib.request.urlopen(req, timeout=5) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def _post_json(port, path, payload, token=""):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Study-Token"] = token
    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (port, path),
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def _free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_factory_uses_explicit_shared_dir_and_dynamic_data(tmp_path):
    from app.study_platform import create_study_hub
    (tmp_path / "data.json").write_text(json.dumps({
        "week1": "2026-09-07", "whuTerm": "2026-2027-1",
    }), encoding="utf-8")
    store, svc, hub = create_study_hub(tmp_path)
    assert store.path == tmp_path / "domain.db"
    assert svc._data()["week1"] == "2026-09-07"
    assert svc._data()["whuTerm"] == "2026-2027-1"
    assert "import webview" not in __import__("inspect").getsource(create_study_hub)
    assert hub.app_dir == tmp_path


def test_domain_route_requires_token_and_returns_versioned_shared_data(domain_service, tmp_path):

    hub = study_hub.StudyHub(domain_service, tmp_path)
    status, _, body = hub.handle("GET", "/api/study/domain", query={"domain": "todos"})
    assert status == 401 and json.loads(body)["code"] == "E_AUTH"

    domain_service.apply(make_op("todo_add", text="sidecar 共享待办"))
    status, _, body = hub.handle(
        "GET", "/api/study/domain", headers={"X-Study-Token": hub.token},
        query={"domain": "todos"})
    data = json.loads(body)
    assert status == 200 and data["ok"] is True
    assert data["domain"] == "todos" and data["rev"] >= 1
    assert data["items"][0]["text"] == "sidecar 共享待办"

    status, _, body = hub.handle(
        "GET", "/api/study/domain", headers={"X-Study-Token": hub.token},
        query={"domain": "not_a_domain"})
    assert status == 404 and json.loads(body)["code"] == "E_NOTFOUND"


def test_today_overview_contract_for_tauri_study(domain_service, tmp_path):

    hub = study_hub.StudyHub(domain_service, tmp_path)
    today = date.today().isoformat()
    assert domain_service.apply(make_op("todo_add", text="今日总览待办", date=today))["ok"]
    status, _, body = hub.handle(
        "GET", "/api/study/today", headers={"X-Study-Token": hub.token})
    data = json.loads(body)

    assert status == 200 and data["ok"] is True and data["date"] == today
    assert {
        "todoDue", "todoOverdue", "reviewDue", "reviewOverdue",
        "checkinPending", "checkinDone", "checkinTotal", "mistakeDue",
        "dueSoon", "dueOverdue", "coursesToday", "focusRunning",
    } <= set(data["summary"])
    assert data["summary"]["todoDue"] >= 1
    todo_items = [item for item in data["reminders"] if item.get("type") == "todo"]
    assert any(item.get("text") == "今日总览待办" for item in todo_items)


def test_headless_sidecar_health_and_cross_process_domain_read(tmp_path):
    from chat.chat_store import ChatStore
    chat = ChatStore(tmp_path / "chat.db")
    assert chat.append([{
        "id": "sidecar-chat-1", "role": "user",
        "text": "sidecar 里的聊天", "at": "2026-12-28T10:00:00",
    }])["added"] == 1
    chat.close()

    plugin_dir = tmp_path / "plugins" / "sidecar-demo"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "plugin.json").write_text(json.dumps({
        "id": "sidecar-demo", "name": "Sidecar 插件", "kind": "tool",
        "config": [{"key": "token", "label": "令牌", "secret": True}],
    }, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "plugins.json").write_text(json.dumps({
        "on": {"sidecar-demo": True},
        "cfg": {"sidecar-demo": {"token": "SIDECAR_SECRET"}},
    }, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "data.json").write_text(json.dumps({
        "skin": "sakura", "theme": "樱花",
        "mood": {"joy": 50, "trust": 65}, "aff": {"v": 45},
        "wear": {"eye": "圆眼镜"}, "zoom": 1.1,
    }, ensure_ascii=False), encoding="utf-8")

    cmd = [
        sys.executable, "-u", str(ROOT / "study_sidecar.py"),
        "--app-dir", str(tmp_path), "--preferred-port", str(_free_port()),
    ]
    proc = subprocess.Popen(
        cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8")
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            line = pool.submit(proc.stdout.readline).result(timeout=20)
        assert line, proc.stderr.read()
        ready = json.loads(line)
        assert ready["ok"] is True and ready["port"] > 0 and ready["token"]
        assert Path(ready["app_dir"]) == tmp_path
        assert (tmp_path / "domain.db").exists()

        status, health = _get_json(ready["port"], "/api/study/health", ready["token"])
        assert status == 200 and health == {
            "ok": True, "service": "whalepet-study", "version": 1,
        }
        try:
            _get_json(ready["port"], "/api/study/health")
            raise AssertionError("无 token 的健康检查应返回 401")
        except urllib.error.HTTPError as exc:
            assert exc.code == 401

        status, chat_count = _get_json(ready["port"], "/api/chat/count", ready["token"])
        assert status == 200 and chat_count == {"ok": True, "n": 1}
        status, chat_page = _get_json(
            ready["port"], "/api/chat/messages?limit=10", ready["token"])
        assert status == 200 and chat_page["rows"][0]["text"] == "sidecar 里的聊天"

        status, plugins = _get_json(
            ready["port"], "/api/plugins/list", ready["token"])
        assert status == 200 and plugins["total"] >= 14
        demo = next(item for item in plugins["items"] if item["id"] == "sidecar-demo")
        assert demo["on"] is True
        token_cfg = next(item for item in demo["config"] if item["key"] == "token")
        assert token_cfg["hasValue"] is True and "value" not in token_cfg

        status, pet = _get_json(ready["port"], "/api/pet/status", ready["token"])
        assert status == 200 and pet["character"]["name"] == "糯米"
        assert pet["appearance"]["theme"] == "樱花"
        assert pet["state"]["mood"]["joy"] == 50
        assert len(pet["actions"]) >= 1

        today = date.today().isoformat()
        status, added = _post_json(ready["port"], "/api/study/apply", {
            "kind": "todo_add", "op_id": "tauri:sidecar:add",
            "text": "sidecar 前端写入待办", "date": today,
        }, ready["token"])
        assert status == 200 and added["ok"] is True and added["id"]
        status, completed = _post_json(ready["port"], "/api/study/apply", {
            "kind": "todo_done", "op_id": "tauri:sidecar:done", "id": added["id"],
        }, ready["token"])
        assert status == 200 and completed["ok"] is True
        status, moved = _post_json(ready["port"], "/api/study/apply", {
            "kind": "todo_update", "op_id": "tauri:sidecar:move", "id": added["id"],
            "date": "2026-12-31", "at": "", "clear_at": True,
        }, ready["token"])
        assert status == 200 and moved["ok"] is True
        status, undone = _post_json(ready["port"], "/api/study/apply", {
            "kind": "todo_done", "op_id": "tauri:sidecar:undo", "id": added["id"],
            "done": False,
        }, ready["token"])
        assert status == 200 and undone["ok"] is True
        status, todo_list = _get_json(ready["port"], "/api/study/todos", ready["token"])
        written = next(t for t in todo_list["items"] if t["text"] == "sidecar 前端写入待办")
        assert written["done"] is False and written["date"] == "2026-12-31"

        status, started = _post_json(ready["port"], "/api/study/apply", {
            "kind": "focus_start", "op_id": "tauri:sidecar:focus-start",
            "free": True, "minutes": 1,
        }, ready["token"])
        assert status == 200 and started["ok"] is True and started["at"]
        status, focus_state = _get_json(ready["port"], "/api/study/focus", ready["token"])
        assert status == 200 and focus_state["focus"]
        status, ended = _post_json(ready["port"], "/api/study/apply", {
            "kind": "focus_end", "op_id": "tauri:sidecar:focus-end",
            "at": started["at"],
        }, ready["token"])
        assert status == 200 and ended["ok"] is True

        from domain.domain_service import DomainService
        from domain.domain_store import DomainStore    
        other = DomainService(DomainStore(tmp_path / "domain.db", data_path=tmp_path / "data.json"))
        assert other.apply(make_op("todo_add", text="另一进程写入"))["ok"]
        status, data = _get_json(
            ready["port"], "/api/study/domain?domain=todos", ready["token"])
        assert status == 200
        assert any(item["text"] == "另一进程写入" for item in data["items"])
    finally:
        proc.kill()
        proc.wait(timeout=10)
