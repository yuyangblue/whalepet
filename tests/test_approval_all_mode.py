# -*- coding: utf-8 -*-
import main
from agent_tool_router import AgentToolRouter, PLUGIN_CONFIRM, UI_CONFIRM


class FakePluginHost:
    def has_tool(self, name):
        return name in {"qq_send", "px_qq_send"}

    def call_tool(self, name, args):
        return {"ok": True, "sent": name, "args": args}


def test_router_all_mode_auto_applies_plugin_send():
    calls = []

    def decider(scope, name, args):
        return {"auto": True, "all": True, "key": "plugin:qq_send"}

    def auto_apply(kind, payload):
        calls.append((kind, payload))
        return {"ok": True, "summary": "sent"}

    api = type("Api", (), {
        "approval_decision": staticmethod(decider),
        "approval_auto_apply": staticmethod(auto_apply),
    })()
    router = AgentToolRouter(
        api,
        backend_tools=set(),
        learn_tools=set(),
        learn_confirm=set(),
        plugin_host=FakePluginHost(),
        plugin_confirm=PLUGIN_CONFIRM,
        ui_confirm=UI_CONFIRM,
    )

    result = router.call("qq_send", {"to": "group", "text": "hi"})

    assert result["ok"] is True
    assert calls == [(
        "plugin_tool",
        {"name": "qq_send", "args": {"to": "group", "text": "hi"}},
    )]


def test_host_confirm_path_skips_card_in_all_mode():
    api = object.__new__(main.Api)
    executed = {}

    api.approval_allows_everything = lambda: True

    def fake_apply(kind, payload, op_id):
        executed.update(kind=kind, payload=payload, op_id=op_id)
        return {"ok": True, "summary": "done"}

    api._action_apply_op = fake_apply

    result = main.Api._host_confirm_or_run(
        api,
        "shell_exec",
        {"command": "echo hi", "cwd": "", "timeout": 5},
        win=None,
        cfg={"autoApprove": False},
    )

    assert result["ok"] is True
    assert executed["kind"] == "shell_exec"
    assert executed["payload"]["command"] == "echo hi"


class FakeActionCenter:
    def __init__(self):
        self.emitted = 0

    def propose(self, kind, args, **kwargs):
        return {"ok": True, "created": True, "status": "pending", "action_id": "a1"}


def test_action_propose_all_mode_applies_immediately_without_pending_event():
    api = object.__new__(main.Api)
    api._actions = FakeActionCenter()
    api.approval_allows_everything = lambda: True
    api._learn_guard_for = lambda kind, args: {}
    api._action_desc = lambda kind, args: "运行命令"

    def fake_apply(aid, yes):
        assert aid == "a1" and yes is True
        return {"ok": True, "status": "done", "action_id": aid, "summary": "done"}

    emitted = []
    api.action_apply = fake_apply
    api._action_emit = lambda rec, win=None, win_tag=None: emitted.append(rec)

    result = main.Api.action_propose(api, {
        "kind": "shell_exec",
        "args": {"command": "echo hi"},
    })

    assert result["status"] == "done"
    assert result["autoApproved"] is True
    assert emitted == []
