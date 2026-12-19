# -*- coding: utf-8 -*-
from conftest import make_op


def test_same_day_open_todo_dedup_then_allow_after_done(domain_service):
    day = "2026-12-18"
    r1 = domain_service.apply(make_op("todo_add", text="证书填写", date=day))
    assert r1["ok"] is True, r1
    tid = r1["id"]

    r2 = domain_service.apply(make_op("todo_add", text="证书填写", date=day))
    assert r2["ok"] is True
    assert r2.get("already") is True
    assert r2["id"] == tid
    assert len(domain_service._list("todos")) == 1

    done = domain_service.apply(make_op("todo_done", id=tid))
    assert done["ok"] is True, done

    r3 = domain_service.apply(make_op("todo_add", text="证书填写", date=day))
    assert r3["ok"] is True
    assert not r3.get("already")
    assert r3["id"] != tid
    todos = domain_service._list("todos")
    assert len(todos) == 2
    assert {t["done"] for t in todos} == {True, False}


def test_todo_update_and_delete_only_target(domain_service):
    a = domain_service.apply(make_op("todo_add", text="写作业", date="2026-12-18"))
    b = domain_service.apply(make_op("todo_add", text="写作业", date="2026-12-19"))
    assert a["ok"] and b["ok"]

    upd = domain_service.apply(make_op(
        "todo_update", id=a["id"], date="2026-12-20", at="2026-12-20T09:30"
    ))
    assert upd["ok"] is True, upd
    rows = {t["id"]: t for t in domain_service._list("todos")}
    assert rows[a["id"]]["date"] == "2026-12-20"
    assert rows[a["id"]]["at"] == "2026-12-20T09:30"
    assert rows[b["id"]]["date"] == "2026-12-19"

    deleted = domain_service.apply(make_op("todo_delete", id=b["id"]))
    assert deleted["ok"] is True, deleted
    ids = {t["id"] for t in domain_service._list("todos")}
    assert b["id"] not in ids and a["id"] in ids


def test_invalid_todo_schedule_rejected(domain_service):
    r = domain_service.apply(make_op("todo_add", text="日期错误", date="12-18"))
    assert r["ok"] is False
    assert "日期" in r["err"]
