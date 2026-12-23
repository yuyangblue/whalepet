# -*- coding: utf-8 -*-
"""v258：学习平台接口加固回归（校验、落盘、目标管理、专注自由模式、未迁移操作、MCP/REST 补全）。"""
import json
import sqlite3
from datetime import date, timedelta

from conftest import make_op


def _hub(domain_service, tmp_path):
    import study_hub
    return study_hub.StudyHub(domain_service, tmp_path)


def test_review_date_required_real_date_and_reminder_at(domain_service):
    bad_inputs = [
        {"subject": "高数"},
        {"subject": "高数", "date": ""},
        {"subject": "高数", "date": "   "},
        {"subject": "高数", "date": "2026-02-30"},
        {"subject": "高数", "date": "2026-13-45"},
        {"subject": "高数", "date": "2026/12/25"},
        {"subject": "高数", "date": "2026-12-25", "at": "25:00"},
        {"subject": "高数", "date": "2026-12-25", "at": "2026-12-26T08:00"},
    ]
    for payload in bad_inputs:
        r = domain_service.apply(make_op("review_add", **payload))
        assert r["ok"] is False, (payload, r)
        assert r.get("code") == "E_VALIDATION", (payload, r)
    assert domain_service._list("review_plans") == []

    ok = domain_service.apply(make_op("review_add", subject="高数", chapter="积分",
                                      date="2026-12-25", at="20:30"))
    assert ok["ok"] is True
    rid = ok["data"]["id"]
    assert ok["data"]["item"]["at"] == "2026-12-25T20:30"
    assert ok["data"]["item"]["createdAt"]

    up = domain_service.apply(make_op("review_update", id=rid, at="08:05"))
    assert up["ok"] and up["data"]["item"]["at"] == "2026-12-25T08:05"
    clr = domain_service.apply(make_op("review_update", id=rid, at=""))
    assert clr["ok"] and clr["data"]["item"]["at"] == ""
    # 改日期保留置空后的 at，不报错
    mv = domain_service.apply(make_op("review_update", id=rid, date="2026-12-28"))
    assert mv["ok"] and mv["data"]["item"]["date"] == "2026-12-28"
    dn = domain_service.apply(make_op("review_update", id=rid, done=True))
    assert dn["ok"] and dn["data"]["item"]["done"] is True and dn["data"]["item"]["doneAt"]

    # MCP schema 也要有 at，且 date 必填
    import study_hub
    tools = {t["name"]: t for t in study_hub.MCP_TOOLS}
    assert "at" in tools["study_review_add"]["inputSchema"]["properties"]
    assert "date" in tools["study_review_add"]["inputSchema"]["required"]


def test_review_plan_ai_dedup_key_includes_at(domain_service):
    items = [
        {"subject": "高数", "chapter": "积分", "date": "2026-12-25", "at": "08:00"},
        {"subject": "高数", "chapter": "积分", "date": "2026-12-25", "at": "20:00"},
        {"subject": "高数", "chapter": "积分", "date": "2026-12-25", "at": "08:00"},
    ]
    r = domain_service.apply(make_op("review_plan_ai", items=items))
    assert r["ok"] is True
    assert len(r["data"]["added"]) == 2 and r["data"]["skipped"] == 1
    again = domain_service.apply(make_op("review_plan_ai", items=items))
    assert again["ok"] and again.get("already") is True and again["data"]["added"] == []


def test_review_shift_overdue_and_range(domain_service):
    today = date.today()
    tk = today.isoformat()
    old = (today - timedelta(days=3)).isoformat()
    fut = (today + timedelta(days=2)).isoformat()
    od = domain_service.apply(make_op("review_add", subject="高数", chapter="逾期", date=old, at="08:00"))
    done = domain_service.apply(make_op("review_add", subject="英语", chapter="已完成逾期", date=old))
    domain_service.apply(make_op("review_done", id=done["data"]["id"], done=True))
    future = domain_service.apply(make_op("review_add", subject="物理", chapter="未来", date=fut))
    assert od["ok"] and future["ok"]

    # 逾期一键顺延到今天
    sh = domain_service.apply(make_op("review_shift", days=0, only_overdue=True))
    assert sh["ok"] and sh["data"]["updated"] == 1
    assert sh["data"]["changes"][0]["to"] == tk
    by_id = {x["id"]: x for x in domain_service._list("review_plans")}
    assert by_id[od["data"]["id"]]["date"] == tk
    assert by_id[od["data"]["id"]]["at"] == tk + "T08:00"
    assert by_id[done["data"]["id"]]["date"] == old   # 完成的不动
    assert by_id[future["data"]["id"]]["date"] == fut

    # ids 限定平移
    sh2 = domain_service.apply(make_op("review_shift", days=2, ids=[future["data"]["id"]]))
    assert sh2["ok"] and sh2["data"]["updated"] == 1
    by_id = {x["id"]: x for x in domain_service._list("review_plans")}
    assert by_id[future["data"]["id"]]["date"] == (today + timedelta(days=4)).isoformat()

    # 非法 days
    bad = domain_service.apply(make_op("review_shift", days="x"))
    assert not bad["ok"] and bad.get("code") == "E_VALIDATION"


def test_course_persists_across_reopen_and_update_delete_by_id(domain_store, memory_files):
    from domain_service import DomainService
    from domain_store import DomainStore
    svc = DomainService(domain_store, mem_writer=memory_files.append)
    r = svc.apply(make_op("course_add", name="离散数学", day=2, start="10:00", end="11:40", place="教五"))
    assert r["ok"], r
    cid = r["data"]["id"]

    db = sqlite3.connect(str(domain_store.path))
    try:
        assert db.execute("select count(*) from course_rows").fetchone()[0] == 1
        assert db.execute("select count(*) from domain_records where domain='courses'").fetchone()[0] == 1
    finally:
        db.close()

    # 换一个连接/服务实例（相当于重启）仍在
    svc2 = DomainService(DomainStore(domain_store.path), mem_writer=memory_files.append)
    assert [c["name"] for c in svc2._list("courses")] == ["离散数学"]

    up = svc2.apply(make_op("course_update", id=cid, place="教四", start="09:00"))
    assert up["ok"], up
    assert svc2._list("courses")[0]["place"] == "教四"
    rm = svc2.apply(make_op("course_delete", id=cid))
    assert rm["ok"], rm
    assert svc2._list("courses") == []


def test_store_write_failure_is_not_fake_success(domain_service, monkeypatch):
    orig = domain_service.store.replace_domain
    domain_service.store.replace_domain = lambda *a, **k: {"ok": False, "err": "disk full"}
    try:
        r = domain_service.apply(make_op("review_add", subject="高数", chapter="写不进去", date="2026-12-25"))
        assert r["ok"] is False and r.get("code") == "E_STORE", r
        c = domain_service.apply(make_op("course_add", name="写不进去", day=1, start="08:00"))
        assert c["ok"] is False and c.get("code") == "E_STORE", c
    finally:
        domain_service.store.replace_domain = orig
    assert domain_service._list("review_plans") == []
    assert domain_service._list("courses") == []


def test_goal_alias_update_done_delete(domain_service):
    r = domain_service.apply(make_op("goal_add", text="考研英语"))
    assert r["ok"], r
    gid = r["data"]["id"]
    assert domain_service._list("goals")[0]["title"] == "考研英语"
    dup = domain_service.apply(make_op("goal_add", title="考研英语"))
    assert dup["ok"] is False and dup.get("code") == "E_CONFLICT"

    add_step = domain_service.apply(make_op("goal_update", id=gid, add_step="每天背单词"))
    assert add_step["ok"], add_step
    up_step = domain_service.apply(make_op("goal_update", id=gid, done_step="背单词"))
    assert up_step["ok"] and up_step["data"]["status"] == "done"
    re = domain_service.apply(make_op("goal_done", id=gid, done=False))
    assert re["ok"] and re["data"]["status"] == "active"
    dn = domain_service.apply(make_op("goal_done", id=gid))
    assert dn["ok"] and dn["data"]["status"] == "done"

    delr = domain_service.apply(make_op("goal_delete", id=gid))
    assert delr["ok"] and domain_service._list("goals") == []
    missing = domain_service.apply(make_op("goal_done", id="不存在"))
    assert missing["ok"] is False and missing.get("code") == "E_NOTFOUND"


def test_focus_start_free_ignores_text_and_no_text(domain_service):
    r1 = domain_service.apply(make_op("focus_start", minutes=25, free=True, text="[测试]"))
    assert r1["ok"], r1
    assert r1["sync"]["kind"] == "focus_start"
    assert domain_service.snapshot()["focus"] is not None
    assert domain_service.apply(make_op("focus_cancel"))["ok"]

    r2 = domain_service.apply(make_op("focus_start", minutes=10, free=True))
    assert r2["ok"], r2
    assert domain_service.snapshot()["focus"] is not None
    assert domain_service.apply(make_op("focus_cancel"))["ok"]


def test_checkin_rename_and_daylog_add_alias(domain_service):
    c = domain_service.apply(make_op("checkin_add", name="背单词"))
    assert c["ok"]
    cid = c["data"]["id"] if "data" in c else domain_service._list("checkin_tasks")[0]["id"]
    ren = domain_service.apply(make_op("checkin_rename", id=cid, name="英语单词"))
    assert ren["ok"], ren
    assert domain_service._list("checkin_tasks")[0]["name"] == "英语单词"

    tk = date.today().isoformat()
    dl = domain_service.apply(make_op("daylog_add", date=tk, study_min=30, topics=["高数"]))
    assert dl["ok"], dl
    row = domain_service._map("daylog")[tk]
    assert row["study_min"] == 30 and "高数" in row["topics"]


def test_mcp_tool_catalog_and_categories(domain_service, tmp_path):
    hub = _hub(domain_service, tmp_path)
    import study_hub
    names = {t["name"] for t in study_hub.MCP_TOOLS}
    assert len(names) >= 30
    for n in ("study_checkin_add", "study_checkin_mark", "study_checkin_rename", "study_checkin_delete",
              "study_mistake_add", "study_mistake_review", "study_focus_start", "study_focus_status",
              "study_course_add", "study_course_update", "study_course_delete",
              "study_goal_add", "study_goal_update", "study_goal_done", "study_goal_delete",
              "study_daylog_add", "study_export_plan", "study_review_shift", "study_todo_update",
              "study_todo_delete", "study_due_add", "study_due_update", "study_due_delete"):
        assert n in names, n
    for t in study_hub.MCP_TOOLS:
        assert t["inputSchema"]["type"] == "object" and isinstance(t["description"], str) and t["description"]

    # snapshot 补齐全部模块
    snap = hub.mcp_call("study_snapshot", {})
    assert snap["ok"] is True
    for k in ("reviewPlans", "todos", "checkinTasks", "mistakes", "courses", "goals", "daylog"):
        assert k in snap, k

    # MCP 校验失败要报错
    bad = hub.mcp_call("study_review_add", {"subject": "高数"})
    assert bad["ok"] is False and bad.get("code") == "E_VALIDATION"

    # MCP 各模块能力可用
    assert hub.mcp_call("study_checkin_add", {"name": "MCP打卡"})["ok"]
    ck = domain_service._list("checkin_tasks")[0]
    assert hub.mcp_call("study_checkin_rename", {"id": ck["id"], "name": "MCP打卡改名"})["ok"]
    assert hub.mcp_call("study_checkin_mark", {"id": ck["id"]})["ok"]
    assert hub.mcp_call("study_checkin_delete", {"id": ck["id"]})["ok"]
    assert hub.mcp_call("study_mistake_add", {"subject": "高数", "text": "极限算错"})["ok"]
    m = domain_service._list("mistakes")[0]
    assert hub.mcp_call("study_mistake_review", {"id": m["id"]})["ok"]
    assert hub.mcp_call("study_mistake_delete", {"id": m["id"]})["ok"]
    assert hub.mcp_call("study_todo_add", {"text": "MCP待办", "date": date.today().isoformat()})["ok"]
    td = domain_service._list("todos")[0]
    assert hub.mcp_call("study_todo_update", {"id": td["id"], "text": "MCP待办改"})["ok"]
    assert hub.mcp_call("study_todo_delete", {"id": td["id"]})["ok"]
    assert hub.mcp_call("study_goal_add", {"text": "MCP目标"})["ok"]
    g = domain_service._list("goals")[0]
    assert hub.mcp_call("study_goal_update", {"id": g["id"], "add_step": "第一步"})["ok"]
    assert hub.mcp_call("study_goal_done", {"id": g["id"]})["ok"]
    assert hub.mcp_call("study_goal_delete", {"id": g["id"]})["ok"]
    co = hub.mcp_call("study_course_add", {"name": "MCP课", "day": 1, "start": "08:00"})
    assert co["ok"]
    cid = domain_service._list("courses")[0]["id"]
    assert hub.mcp_call("study_course_update", {"id": cid, "place": "教三"})["ok"]
    assert hub.mcp_call("study_course_delete", {"id": cid})["ok"]
    assert hub.mcp_call("study_due_add", {"name": "MCP倒数日", "date": date.today().isoformat()})["ok"]
    du = domain_service._list("dues")[0]
    assert hub.mcp_call("study_due_update", {"id": du["id"], "name": "MCP倒数日改"})["ok"]
    assert hub.mcp_call("study_due_delete", {"id": du["id"]})["ok"]
    assert hub.mcp_call("study_daylog_add", {"study_min": 20, "note": "MCP记一笔"})["ok"]
    assert hub.mcp_call("study_focus_start", {"minutes": 5, "free": True, "text": "忽略我"})["ok"]
    assert hub.mcp_call("study_focus_cancel", {})["ok"]
    ex = hub.mcp_call("study_export_plan", {})
    assert ex["ok"] and ex["plan"]["format"] == study_hub.PLAN_FORMAT
    assert hub.mcp_call("study_review_add", {"subject": "化学", "date": date.today().isoformat()})["ok"]
    sh = hub.mcp_call("study_review_shift", {"days": 1, "only_overdue": True})
    assert sh["ok"] is True


def test_rest_read_endpoints_and_error_codes(domain_service, tmp_path):
    hub = _hub(domain_service, tmp_path)
    h = {"X-Study-Token": hub.token}
    tk = date.today().isoformat()
    domain_service.apply(make_op("review_add", subject="高数", chapter="极限", date=tk))
    domain_service.apply(make_op("todo_add", text="整理错题", date=tk))
    domain_service.apply(make_op("checkin_add", name="背单词"))
    domain_service.apply(make_op("mistake_add", subject="高数", text="算错"))
    domain_service.apply(make_op("course_add", name="高数", day=1, start="08:00"))
    domain_service.apply(make_op("goal_add", title="期末"))
    domain_service.apply(make_op("day_log", study_min=30))
    domain_service.apply(make_op("due_add", name="考试", date=tk))

    for p in ("/api/study/review", "/api/study/todos", "/api/study/checkins",
              "/api/study/mistakes", "/api/study/courses", "/api/study/goals",
              "/api/study/dues", "/api/study/daylog", "/api/study/focus"):
        st, _, body = hub.handle("GET", p, headers=h)
        data = json.loads(body)
        assert st == 200 and data["ok"] is True, (p, st, data)
    st, _, body = hub.handle("GET", "/api/study/review", headers=h)
    data = json.loads(body)
    assert data["items"] and data["items"][0]["subject"] == "高数"
    st, _, body = hub.handle("GET", "/api/study/daylog", headers=h, query={"day": tk})
    assert json.loads(body)["entry"]["study_min"] == 30

    st, _, body = hub.handle("GET", "/api/study/health")
    assert st == 401 and json.loads(body)["code"] == "E_AUTH"
    st, _, body = hub.handle("GET", "/api/study/nope", headers=h)
    assert st == 404 and json.loads(body)["code"] == "E_NOTFOUND"
    st, _, body = hub.handle("POST", "/api/study/apply", json.dumps({"kind": "todo_add"}).encode(), headers=h)
    assert st == 400 and json.loads(body)["code"] == "E_BAD_REQUEST"

    # 写入失败错误码可分支
    r = hub.handle("POST", "/api/study/apply",
                   json.dumps({"kind": "review_delete", "op_id": "x1", "id": "不存在"}).encode(),
                   headers=h)[2]
    assert json.loads(r)["code"] == "E_NOTFOUND"
    r = hub.handle("POST", "/api/study/apply",
                   json.dumps({"kind": "review_add", "op_id": "x2", "subject": "高数"}).encode(),
                   headers=h)[2]
    assert json.loads(r)["code"] == "E_VALIDATION"
