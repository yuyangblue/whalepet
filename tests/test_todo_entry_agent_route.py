# -*- coding: utf-8 -*-
import main
from agent_tool_router import AgentToolRouter, LEARN_CONFIRM, UI_CONFIRM


def test_todo_entry_writes_require_confirmation():
    router = AgentToolRouter(
        object(),
        main.Api.BACKEND_TOOLS,
        main.Api.LEARN_TOOLS,
        main.Api.LEARN_CONFIRM,
        ui_confirm=UI_CONFIRM,
    )
    for name in ("todo_entry_add", "todo_entry_toggle", "todo_entry_delete"):
        route = router.resolve(name)
        assert route.scope == LEARN_CONFIRM
        assert route.approval == "confirm"


def test_learn_apply_whitelist_keeps_entry_fields():
    api = object.__new__(main.Api)
    captured = {}

    def fake_learn_apply(op):
        captured.update(op)
        return {"ok": True}

    api.learn_apply = fake_learn_apply
    result = main.Api._learn_apply_op(
        api,
        "todo_entry_toggle",
        {"id": "todo-1", "entry_id": "entry-2", "text": "不应覆盖切换参数",
         "evil": "drop"},
        "op-entry-1",
    )

    assert result["ok"] is True
    assert captured == {
        "op_id": "op-entry-1",
        "kind": "todo_entry_toggle",
        "id": "todo-1",
        "entry_id": "entry-2",
        "text": "不应覆盖切换参数",
    }
