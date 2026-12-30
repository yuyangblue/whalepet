# -*- coding: utf-8 -*-
"""事件总线（M4）测试：emit/poll、桥接 JS 解析、/api/agent/events/poll 端点。"""
import json

from core.event_bus import EventBus, parse_bridge_js

def test_event_bus_emit_poll_and_parse():
    bus = EventBus()
    bus.emit({"kind": "notice", "text": "hi"})
    bus.emit("not-a-dict")  # 非 dict 忽略
    payload = parse_bridge_js('window.__bridgeIn && window.__bridgeIn({"kind":"mail","id":1})')
    assert payload == {"kind": "mail", "id": 1}
    assert parse_bridge_js("nothing here") is None
    bus.emit(payload)
    items = bus.poll()
    assert len(items) == 2 and items[0]["kind"] == "notice" and items[1]["kind"] == "mail"
    assert bus.poll() == []


def test_agent_events_poll_endpoint(tmp_path):
    from chat.agent_hub import AgentHub
    bus = EventBus()
    bus.emit({"kind": "notice", "text": "x"})

    class _Runner:
        def specs(self):
            return []

    class _Send:
        pass

    agent = AgentHub(tmp_path, "t", _Runner(), _Send(), event_bus=bus)
    status, _ctype, body = agent.handle(
        "GET", "/api/agent/events/poll", headers={"X-Study-Token": "t"})
    data = json.loads(body)
    assert status == 200 and data["events"][0]["kind"] == "notice"
    assert agent.handle("GET", "/api/agent/events/poll")[0] == 401
