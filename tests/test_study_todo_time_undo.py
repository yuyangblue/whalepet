# -*- coding: utf-8 -*-
"""v262：待办完成/恢复、日期与提醒时间编辑。"""
from domain.domain_service import DomainService
from domain.domain_store import DomainStore
from domain import study_hub

def _svc(tmp_path):
    store = DomainStore(tmp_path / "domain.db", data_path=tmp_path / "data.json")
    return DomainService(store, data_provider=lambda: {})


def test_todo_done_and_undo_keep_original_time(tmp_path):
    svc = _svc(tmp_path)
    r = svc.apply({"kind": "todo_add", "op_id": "t-add", "text": "计导考试",
                   "at": "2026-12-31T00:26"})
    assert r["ok"], r
    tid = r["id"]
    r = svc.apply({"kind": "todo_done", "op_id": "t-done", "id": tid})
    assert r["ok"] and r["summary"].startswith("已完成"), r
    t = svc._todos()[0]
    assert t["done"] is True and t.get("doneAt")
    r = svc.apply({"kind": "todo_done", "op_id": "t-undo", "id": tid, "done": False})
    assert r["ok"] and "恢复为未完成" in r["summary"], r
    t = svc._todos()[0]
    assert t["done"] is False and "doneAt" not in t and t["at"] == "2026-12-31T00:26"
    r = svc.apply({"kind": "todo_done", "op_id": "t-undo2", "id": tid, "done": False})
    assert r["ok"] and r.get("already") is True


def test_todo_update_date_and_clear_time(tmp_path):
    svc = _svc(tmp_path)
    r = svc.apply({"kind": "todo_add", "op_id": "u-add", "text": "概率论",
                   "at": "2027-01-11T00:24"})
    tid = r["id"]
    r = svc.apply({"kind": "todo_update", "op_id": "u-1", "id": tid,
                   "date": "2027-01-11", "at": "", "clear_at": True})
    assert r["ok"], r
    t = svc._todos()[0]
    assert t["date"] == "2027-01-11" and "at" not in t
    r = svc.apply({"kind": "todo_update", "op_id": "u-2", "id": tid,
                   "date": "", "at": "2027-01-12T14:30", "clear_at": False})
    assert r["ok"], r
    t = svc._todos()[0]
    assert "date" not in t and t["at"] == "2027-01-12T14:30"


def test_mcp_todo_schemas_support_undo_and_clear_at():
    tools = {t["name"]: t for t in study_hub.MCP_TOOLS}
    assert "done" in tools["study_todo_done"]["inputSchema"]["properties"]
    assert "clear_at" in tools["study_todo_update"]["inputSchema"]["properties"]
