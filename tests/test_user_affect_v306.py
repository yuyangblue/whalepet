# -*- coding: utf-8 -*-
"""对话即时情绪增量与情感关心对齐旧版（v306）。"""
import datetime
import json

from chat import bg_cadence as bc
from chat import bg_agent


def _ms(h):
    return int(datetime.datetime(2026, 12, 29, h, 0).timestamp() * 1000)


class FakeBus:
    def __init__(self):
        self.items = []

    def emit(self, payload):
        self.items.append(payload)


def test_keyword_levels_and_decay():
    assert bc.user_affect_level(bc.user_affect_keyword("我真的不想活了")) == "severe"
    assert bc.user_affect_level(bc.user_affect_keyword("压力好大，快崩溃了")) == "low"
    assert bc.user_affect_level(bc.user_affect_keyword("好累，有点丧")) == "low"
    assert bc.user_affect_level(bc.user_affect_keyword("太好了，终于搞定了")) == ""
    assert bc.user_affect_keyword("今天天气不错") is None
    u = bc.user_affect_keyword("好累", now_ms=_ms(10))
    assert u["source"] == "keyword" and u["evidence"] == "好累"
    # 6 小时半衰期
    decayed = bc.user_affect(u, now_ms=_ms(10) + 6 * 3600 * 1000)
    assert abs(decayed["valence"] - u["valence"] / 2) < 0.01


def test_fresh_llm_protects_against_normal_keyword():
    cur = {"valence": 0.6, "distress": 0.0, "energy": 0.7, "confidence": 0.9,
           "source": "llm", "at": datetime.datetime(2026, 12, 29, 10, 0).isoformat()}
    kept = bc.user_affect_keyword("好累", current=cur, now_ms=_ms(10))
    assert kept["source"] == "llm" and kept["valence"] == 0.6
    severe = bc.user_affect_keyword("不想活了", current=cur, now_ms=_ms(10))
    assert severe["distress"] >= 0.8


def test_on_user_message_persists_user_affect_and_care_uses_it(tmp_path):
    bus = FakeBus()
    a = bg_agent.BgAgent(tmp_path, bus, generator=lambda f, t: "抱抱你", presence_fn=lambda: "atDesk")
    now = _ms(10)
    a.on_user_message(now_ms=now, text="压力好大，快崩溃了")
    data = json.loads((tmp_path / "data.json").read_text(encoding="utf-8"))
    assert data["user"]["source"] == "keyword"
    assert bc.user_affect_level(data["user"], now) == "low"
    # 用户情绪低落 + 在座 + 2 小时无聊天 → 触发关心
    a.state["lastUserReplyAt"] = now - 3 * 3600 * 1000
    ev = a._care(now, {"today": "2026-12-29"})
    assert ev and ev["text"] == "抱抱你"
