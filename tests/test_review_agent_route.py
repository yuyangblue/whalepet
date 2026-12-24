# -*- coding: utf-8 -*-
"""v250 阶段 4：复习计划 Agent 工具路由 + 系统提示 + 调度补种。"""
import ast
from pathlib import Path

import main
from agent_tool_router import AgentToolRouter, LEARN_CONFIRM, UI_CONFIRM


def test_review_tools_route():
    router = AgentToolRouter(
        object(),
        main.Api.BACKEND_TOOLS,
        main.Api.LEARN_TOOLS,
        main.Api.LEARN_CONFIRM,
        ui_confirm=UI_CONFIRM,
    )
    # 桌宠只能读学习计划
    assert router.resolve("review_list").scope == "backend"
    # 计划写工具已从桌宠移除，也不再出确认卡
    for name in main.PET_PLAN_WRITE_TOOLS:
        assert name not in main.Api.LEARN_TOOLS, name
        assert name not in main.Api.LEARN_CONFIRM, name
        assert router.resolve(name).scope != LEARN_CONFIRM, name


def test_pet_plan_write_tools_blocked_before_router():
    api = object.__new__(main.Api)
    called = []

    class FakeRouter:
        def call(self, name, args, win=None):
            called.append((name, args))
            return {"ok": True, "summary": "read ok"}

    api._tool_router = FakeRouter()
    for name in main.PET_PLAN_WRITE_TOOLS:
        res = main.Api._run_tool(api, name, {"id": "p1", "text": "x"})
        assert res["ok"] is False, name
        assert "外部 AI" in res["summary"] and "学习平台" in res["summary"], name
    assert called == []
    assert main.Api._run_tool(api, "review_list", {})["summary"] == "read ok"
    assert called == [("review_list", {})]


def test_review_apply_whitelist_passes_fields():
    api = object.__new__(main.Api)
    captured = {}

    def fake_learn_apply(op):
        captured.update(op)
        return {"ok": True}

    api.learn_apply = fake_learn_apply
    res = main.Api._learn_apply_op(
        api, "review_add",
        {"subject": "高数", "chapter": "积分", "date": "2026-12-25",
         "priority": 1, "note": "重做", "evil": "drop"},
        "op-rv-1",
    )
    assert res["ok"] is True
    assert captured == {"op_id": "op-rv-1", "kind": "review_add",
                        "subject": "高数", "chapter": "积分", "date": "2026-12-25",
                        "priority": 1, "note": "重做"}

    # 批量排期 items 透传
    captured.clear()
    items = [{"subject": "英语", "chapter": "Unit3", "date": "2026-12-26"}]
    main.Api._learn_apply_op(api, "review_plan_ai", {"items": items}, "op-rv-2")
    assert captured["items"] == items and captured["kind"] == "review_plan_ai"


def test_review_tools_in_catalog_and_always():
    names = {t["function"]["name"] for t in main.AGENT_TOOLS}
    assert "review_list" in names
    assert not (names & main.PET_PLAN_WRITE_TOOLS)
    assert "review_list" in main.TOOL_ALWAYS
    assert not (main.TOOL_ALWAYS & main.PET_PLAN_WRITE_TOOLS)
    assert "review" in main.TOOL_TAG_SUBSET
    assert not (set(main.TOOL_TAG_SUBSET["review"]) & main.PET_PLAN_WRITE_TOOLS)


def test_pet_prompts_say_plan_is_readonly():
    import tool_catalog as tc
    for block in (tc.STABLE_CHAT_RULES, tc.STABLE_AGENT_RULES):
        assert "review_list" in block
        assert "外部 AI" in block and "学习平台" in block
        for bad in ("review_add", "review_plan_ai", "review_done", "review_stage"):
            assert bad not in block, bad
    assert "review_list" in tc.CORE_AGENT
    assert not (tc.CORE_AGENT & main.PET_PLAN_WRITE_TOOLS)
    root = Path(__file__).resolve().parents[1]
    app = (root / "app.js").read_text(encoding="utf-8")
    assert "学习计划是只读的" in app
    assert "学习计划只能查看和提醒" in app
    assert "review_add" not in app and "review_plan_ai" not in app


def test_review_remind_prompt_and_seed():
    root = Path(__file__).resolve().parents[1]
    pure = (root / "pure.js").read_text(encoding="utf-8")
    assert "reviewRemindTaskPrompt" in pure and "review_list" in pure
    app = (root / "app.js").read_text(encoding="utf-8")
    assert "schedSeedReview" in app and "复习提醒" in app
    # 确认纯函数提示词长度受控（<=300 字，避免被 schedNorm 截断）
    import re
    m = re.search(r"var REVIEW_REMIND_PROMPT = '([^']*)'", pure)
    assert m and len(m.group(1)) <= 300
