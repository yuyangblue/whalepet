# -*- coding: utf-8 -*-
import main
from agent_tool_router import AgentToolRouter, LEARN_CONFIRM, UI_CONFIRM


def test_checkin_writes_route_to_python_learn_confirmation():
    router = AgentToolRouter(
        object(),
        main.Api.BACKEND_TOOLS,
        main.Api.LEARN_TOOLS,
        main.Api.LEARN_CONFIRM,
        ui_confirm=UI_CONFIRM,
    )

    for name in ("checkin_add", "checkin_mark"):
        route = router.resolve(name)
        assert route.scope == LEARN_CONFIRM
        assert route.approval == "confirm"


def test_learn_apply_whitelist_keeps_checkin_name():
    api = object.__new__(main.Api)
    captured = {}

    def fake_learn_apply(op):
        captured.update(op)
        return {"ok": True}

    api.learn_apply = fake_learn_apply
    result = main.Api._learn_apply_op(
        api,
        "checkin_add",
        {"name": "编程题", "untrusted_extra": "drop"},
        "op-1",
    )

    assert result["ok"] is True
    assert captured["kind"] == "checkin_add"
    assert captured["name"] == "编程题"
    assert captured["op_id"] == "op-1"
    assert "untrusted_extra" not in captured
