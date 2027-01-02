# -*- coding: utf-8 -*-
"""主动陪伴 BgAgent 单测（注入假 generator / presence / event_bus）。"""
import datetime
from chat import bg_agent



class FakeBus:
    def __init__(self):
        self.items = []

    def emit(self, payload):
        self.items.append(payload)


def ms(h):
    return int(datetime.datetime(2026, 12, 29, h, 0).timestamp() * 1000)


def _agent(tmp_path, bus, **kw):
    return bg_agent.BgAgent(tmp_path, bus, send_hub=None, generator=lambda f, t: "下午好呀",
                            presence_fn=lambda: "atDesk", **kw)


def test_tick_emits_in_window(tmp_path):
    bus = FakeBus()
    a = _agent(tmp_path, bus)
    ev = a.tick_once(now_ms=ms(10))
    assert ev and ev["type"] == "bg" and ev["text"] == "下午好呀", ev
    assert len(bus.items) == 1


def test_tick_blocked_outside_window(tmp_path):
    bus = FakeBus()
    a = _agent(tmp_path, bus)
    assert a.tick_once(now_ms=ms(3)) is None
    assert bus.items == []


def test_force_emits_regardless(tmp_path):
    bus = FakeBus()
    a = _agent(tmp_path, bus)
    ev = a.force("chat")
    assert ev and bus.items and bus.items[0]["text"] == "下午好呀"


def test_user_message_resets_unanswered(tmp_path):
    bus = FakeBus()
    a = _agent(tmp_path, bus)
    a.tick_once(now_ms=ms(10))
    assert a.state["unanswered"] == 1
    a.on_user_message(now_ms=ms(10))
    assert a.state["unanswered"] == 0


def test_presence_away_blocks(tmp_path):
    bus = FakeBus()
    a = bg_agent.BgAgent(tmp_path, bus, send_hub=None, generator=lambda f, t: "x", presence_fn=lambda: "away")
    assert a.tick_once(now_ms=ms(10)) is None


def test_bg_message_saved_as_pet_role(tmp_path):
    """主动陪伴消息写入 chat.db 用 pet 角色，前端和正常对话一样展示。"""
    from chat.chat_store import ChatStore
    bus = FakeBus()
    a = _agent(tmp_path, bus)
    ev = a.tick_once(now_ms=ms(10))
    assert ev and ev["text"] == "下午好呀"
    rows = ChatStore(tmp_path / "chat.db").all()
    assert rows and rows[0]["role"] == "pet" and rows[0]["text"] == "下午好呀"
