# -*- coding: utf-8 -*-
"""总表 §15：有期限小计划的日期窗口、每日 upsert、统计与确认路由。"""
import main
from agent_tool_router import AgentToolRouter, LEARN_CONFIRM, UI_CONFIRM
from conftest import make_op


def test_sprint_start_check_report_and_upsert(domain_service, monkeypatch):
    import domain_service as ds_mod

    current = {"day": "2026-12-22"}
    monkeypatch.setattr(ds_mod, "today_key", lambda: current["day"])

    started = domain_service.apply(make_op(
        "sprint_start", title="三周离散冲刺", start="2026-12-21",
        end="2026-12-27", daily="一章"))
    assert started["ok"] is True
    sid = started["data"]["id"]
    assert sid.startswith("s") and len(sid) >= 8

    first = domain_service.apply(make_op(
        "sprint_day", sid=sid, day="2026-12-21", plan="集合论", done=1,
        note="看完前两节"))
    assert first["ok"] is True
    # 同一天再写不能新增一行，只更新字段。
    updated = domain_service.apply(make_op(
        "sprint_day", sid=sid, day="2026-12-21", note="习题也写了", done=1))
    assert updated["ok"] is True
    assert updated["data"]["doneDays"] == 1
    assert len(updated["data"]["logs"]) == 1
    assert updated["data"]["logs"][0]["note"] == "习题也写了"

    check = domain_service.apply(make_op("sprint_check", sid=sid, done=1))
    assert check["ok"] is True
    assert check["data"]["logs"][-1]["day"] == "2026-12-22"
    current["day"] = "2026-12-23"
    miss = domain_service.apply(make_op(
        "sprint_day", sid=sid, day="2026-12-23", done=0, note="今天考试"))

    report = domain_service.sprint_report(sid)
    assert report["ok"] is True
    data = report["data"]
    assert data["totalDays"] == 7
    assert data["dayIndex"] == 3
    assert data["elapsedDays"] == 3
    assert data["doneDays"] == 2
    assert data["missedDays"] == 1
    assert data["blankDays"] == 0
    # 今天明确没做，连打在今天中断。
    assert data["streak"] == 0
    assert data["remainingDays"] == 4

    # 空字符串是合法清空，不能被参数白名单吞掉。
    cleared = domain_service.apply(make_op(
        "sprint_day", sid=sid, day="2026-12-21", plan="", note=""))
    row = cleared["data"]["logs"][0]
    assert row["plan"] == "" and row["note"] == ""


def test_sprint_blank_days_streak_and_auto_close(domain_service, monkeypatch):
    import domain_service as ds_mod

    monkeypatch.setattr(ds_mod, "today_key", lambda: "2026-12-26")
    started = domain_service.apply(make_op(
        "sprint_start", title="三天小计划", start="2026-12-21", end="2026-12-23"))
    sid = started["data"]["id"]
    domain_service.apply(make_op(
        "sprint_day", sid=sid, day="2026-12-23", done=1))

    report = domain_service.sprint_report(sid)["data"]
    assert report["status"] == "done"
    assert report["elapsedDays"] == 3
    assert report["doneDays"] == 1
    assert report["blankDays"] == 2
    assert report["streak"] == 1
    assert report["remainingDays"] == 0

    overview = domain_service.sprint_overview("2026-12-26")
    assert overview == []


def test_sprint_weekly_report_counts_done_missed_and_blank(domain_service, monkeypatch):
    import domain_service as ds_mod

    monkeypatch.setattr(ds_mod, "today_key", lambda: "2026-12-23")
    started = domain_service.apply(make_op(
        "sprint_start", title="期末冲刺", start="2026-12-21", end="2026-12-27"))
    sid = started["data"]["id"]
    domain_service.apply(make_op("sprint_day", sid=sid, day="2026-12-21", done=1))
    domain_service.apply(make_op("sprint_day", sid=sid, day="2026-12-22", done=1))
    domain_service.apply(make_op("sprint_day", sid=sid, day="2026-12-23", done=0))

    report = domain_service.day_report(scope="week", day="2026-12-23")
    assert report["ok"] is True
    assert report["start"] == "2026-12-21"
    assert len(report["sprints"]) == 1
    row = report["sprints"][0]
    assert row["id"] == sid
    assert row["week_done"] == 2
    assert row["week_missed"] == 1
    assert row["week_blank"] == 0
    assert row["done_days"] == 2
    assert row["total_days"] == 7


def test_sprint_overview_highlights_at_most_one(domain_service, monkeypatch):
    import domain_service as ds_mod

    monkeypatch.setattr(ds_mod, "today_key", lambda: "2026-12-23")
    for title in ("计划甲", "计划乙"):
        domain_service.apply(make_op(
            "sprint_start", title=title, start="2026-12-21", end="2026-12-27"))
    overview = domain_service.sprint_overview("2026-12-23")
    assert len(overview) == 1


def test_sprint_requires_valid_window(domain_service):
    bad_title = domain_service.apply(make_op("sprint_start", end="2026-12-31"))
    assert bad_title["ok"] is False
    bad_range = domain_service.apply(make_op(
        "sprint_start", title="反向日期", start="2026-12-31", end="2026-12-01"))
    assert bad_range["ok"] is False
    no_active = domain_service.apply(make_op("sprint_check"))
    assert no_active["ok"] is False


def test_sprint_routes_are_confirm_and_field_whitelist_preserves_empty():
    router = AgentToolRouter(
        object(),
        main.Api.BACKEND_TOOLS,
        main.Api.LEARN_TOOLS,
        main.Api.LEARN_CONFIRM,
        ui_confirm=UI_CONFIRM,
    )
    for name in ("sprint_start", "sprint_day", "sprint_check"):
        route = router.resolve(name)
        assert route.scope == LEARN_CONFIRM
        assert route.approval == "confirm"
    assert router.resolve("sprint_report").approval == "none"

    api = object.__new__(main.Api)
    captured = {}

    def fake_learn_apply(op):
        captured.update(op)
        return {"ok": True}

    api.learn_apply = fake_learn_apply
    result = main.Api._learn_apply_op(
        api, "sprint_day",
        {"sid": "s1", "day": "2026-12-21", "plan": "", "note": "做完", "done": 1},
        "op-sprint")
    assert result["ok"] is True
    assert captured["kind"] == "sprint_day"
    assert captured["op_id"] == "op-sprint"
    assert captured["plan"] == ""
    assert captured["note"] == "做完"
    assert captured["done"] == 1
