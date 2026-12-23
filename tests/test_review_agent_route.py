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
    # 读工具直接走后端
    assert router.resolve("review_list").scope == "backend"
    # 写工具先弹确认卡
    for name in ("review_add", "review_done", "review_plan_ai"):
        route = router.resolve(name)
        assert route.scope == LEARN_CONFIRM, name
        assert route.approval == "confirm", name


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
    assert {"review_list", "review_add", "review_done", "review_plan_ai"} <= names
    assert "review_list" in main.TOOL_ALWAYS
    assert "review_add" in main.TOOL_ALWAYS
    assert "review" in main.TOOL_TAG_SUBSET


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
