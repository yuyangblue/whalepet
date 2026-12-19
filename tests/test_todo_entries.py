# -*- coding: utf-8 -*-
from conftest import make_op


def test_todo_entries_append_toggle_delete(domain_service):
    parent = domain_service.apply(make_op("todo_add", text="操作系统比赛"))
    assert parent["ok"] is True
    tid = parent["id"]

    first = domain_service.apply(make_op(
        "todo_entry_add", id=tid, text="完成报名"))
    second = domain_service.apply(make_op(
        "todo_entry_add", keyword="操作系统", text="写完初赛方案"))
    assert first["ok"] and second["ok"]
    assert first["entry"]["id"] != second["entry"]["id"]

    todo = next(t for t in domain_service._list("todos") if t["id"] == tid)
    assert [e["text"] for e in todo["entries"]] == ["完成报名", "写完初赛方案"]
    assert all(e["done"] is False for e in todo["entries"])

    toggled = domain_service.apply(make_op(
        "todo_entry_toggle", id=tid, entry_id=first["entry"]["id"]))
    assert toggled["ok"] is True
    assert toggled["done"] is True

    deleted = domain_service.apply(make_op(
        "todo_entry_delete", id=tid, entry_id=second["entry"]["id"]))
    assert deleted["ok"] is True

    todo = next(t for t in domain_service._list("todos") if t["id"] == tid)
    assert len(todo["entries"]) == 1
    assert todo["entries"][0]["id"] == first["entry"]["id"]
    assert todo["entries"][0]["doneAt"]


def test_todo_done_and_update_keep_entries(domain_service):
    parent = domain_service.apply(make_op("todo_add", text="长期项目"))
    tid = parent["id"]
    added = domain_service.apply(make_op("todo_entry_add", id=tid, text="第一次进展"))
    assert added["ok"]

    done = domain_service.apply(make_op("todo_done", id=tid))
    assert done["ok"]
    updated = domain_service.apply(make_op("todo_update", id=tid, date="2026-12-31"))
    assert updated["ok"]

    todo = next(t for t in domain_service._list("todos") if t["id"] == tid)
    assert todo["done"] is True
    assert todo["date"] == "2026-12-31"
    assert len(todo["entries"]) == 1
    assert todo["entries"][0]["text"] == "第一次进展"


def test_todo_entry_requires_parent_and_content(domain_service):
    missing_parent = domain_service.apply(make_op(
        "todo_entry_add", keyword="不存在的项目", text="进展"))
    assert missing_parent["ok"] is False
    assert missing_parent["code"] == "E_NOTFOUND"

    parent = domain_service.apply(make_op("todo_add", text="有项目"))
    empty = domain_service.apply(make_op("todo_entry_add", id=parent["id"], text="  "))
    assert empty["ok"] is False
    assert "进展" in empty["err"]
