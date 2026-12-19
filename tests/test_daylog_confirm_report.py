# -*- coding: utf-8 -*-
"""#120 等价端到端：口头时长 -> 确认工具/参数 -> 事务落库 -> 周报汇总。"""
import approval_policy
import main
from agent_tool_router import AgentToolRouter, LEARN_CONFIRM, UI_CONFIRM
from conftest import make_op


def test_daylog_route_confirmation_and_rememberable(tmp_path):
    router = AgentToolRouter(
        object(),
        main.Api.BACKEND_TOOLS,
        main.Api.LEARN_TOOLS,
        main.Api.LEARN_CONFIRM,
        ui_confirm=UI_CONFIRM,
    )
    route = router.resolve("day_log")
    assert route.scope == LEARN_CONFIRM
    assert route.approval == "confirm"

    policy_path = tmp_path / "approvals.json"
    assert approval_policy.grant(policy_path, "day_log")["ok"] is True
    policy = approval_policy.load_policy(policy_path)
    assert approval_policy.info(
        "day_log", {"study_min": 45}, allowed=policy["allow"])["auto"] is True


def test_learn_apply_passes_daylog_fields_including_set_mode():
    api = object.__new__(main.Api)
    captured = {}

    def fake_learn_apply(op):
        captured.update(op)
        return {"ok": True}

    api.learn_apply = fake_learn_apply
    result = main.Api._learn_apply_op(api, "day_log", {
        "day": "2026-12-19", "study_min": "90", "play_min": 20,
        "topics": ["离散", "概率"], "note": "口述补记", "mode": "set",
    }, "op-day")
    assert result["ok"] is True
    assert captured == {
        "kind": "day_log", "op_id": "op-day",
        "day": "2026-12-19", "study_min": "90", "play_min": 20,
        "topics": ["离散", "概率"], "note": "口述补记", "mode": "set",
    }


def test_confirmed_daylog_ops_accumulate_dedupe_and_feed_week(domain_service):
    day = "2026-12-19"
    first = domain_service.apply(make_op(
        "day_log", day=day, study_min=45, play_min=10,
        topics=["离散", "离散"], note="先记一段"))
    assert first["ok"] is True
    assert first["data"]["study_min"] == 45
    assert first["data"]["topics"] == ["离散"]

    second = domain_service.apply(make_op(
        "day_log", day=day, study_min=30, topics=["概率"], note="继续"))
    assert second["ok"] is True
    row = second["data"]
    assert row["study_min"] == 75
    assert row["play_min"] == 10
    assert row["topics"] == ["离散", "概率"]
    assert row["note"] == "继续"

    # set 是覆盖当天数值和 topics，但未传的备注保留。
    replaced = domain_service.apply(make_op(
        "day_log", day=day, study_min=60, mode="set", topics=["计导"]))
    assert replaced["data"]["study_min"] == 60
    assert replaced["data"]["play_min"] == 10
    assert replaced["data"]["topics"] == ["计导"]
    assert replaced["data"]["note"] == "继续"

    week = domain_service.day_report("week", day=day)
    assert week["ok"] is True
    assert week["study_min"] == 60
    assert week["play_min"] == 10
    assert week["active_days"] == 1
    assert ("计导", 1) in week["top_topics"]
    cal_day = next(x for x in week["calendar"] if x["day"] == day)
    assert cal_day["has_log"] is True
    assert cal_day["study_min"] == 60

    day_report = domain_service.day_report("day", day=day)
    assert day_report["study_min"] == 60
    assert day_report["calendar"][0]["note"] == "继续"


def test_empty_daylog_rejected_without_write(domain_service):
    result = domain_service.apply(make_op("day_log", study_min="bad"))
    assert result["ok"] is False
    assert domain_service.day_report("day", day="2026-12-19")["empty"] is True
