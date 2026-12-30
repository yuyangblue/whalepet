# -*- coding: utf-8 -*-
"""主动陪伴节奏状态机纯函数测试（确定性）。"""
import datetime

from chat import bg_cadence as bc


def ms(h, m=0, day=29):
    return int(datetime.datetime(2026, 12, day, h, m).timestamp() * 1000)


def test_outside_active_hours():
    r = bc.decision({}, {}, {}, now=ms(3))
    assert r["allow"] is False and r["reason"] == "outside-active-hours", r


def test_presence_away():
    r = bc.decision({}, {}, {"presence": "away"}, now=ms(10))
    assert r["allow"] is False and r["reason"] == "presence-away", r


def test_dialog_protection():
    now = ms(10)
    r = bc.decision({}, {"lastUserReplyAt": now - 60_000}, {}, now=now)
    assert r["allow"] is False and r["reason"] == "dialog-protection", r


def test_backoff():
    now = ms(10)
    r = bc.decision({}, {"nextAllowedAt": now + 600_000}, {}, now=now)
    assert r["allow"] is False and r["reason"] == "backoff", r


def test_crisis_exempt():
    r = bc.decision({"kind": "crisis"}, {}, {}, now=ms(3))
    assert r["allow"] is True and r["channel"] == "bubble", r


def test_transaction_exempt():
    assert bc.decision({"kind": "transaction"}, {}, {}, now=ms(3))["channel"] == "notify"
    assert bc.decision({"kind": "transaction", "silent": True}, {}, {}, now=ms(3))["channel"] == "silent"


def test_ready_in_window():
    r = bc.decision({"kind": "proactive"}, {}, {}, now=ms(10))
    assert r["allow"] is True and r["channel"] == "bubble" and r["reason"] == "ready", r


def test_circuit_breaker():
    now = ms(10)
    st = {"dayKey": bc.day_key(now), "circuit": {"proactive": bc.CIRCUIT_PER_DAY_KIND}}
    r = bc.decision({"kind": "proactive"}, st, {}, now=now)
    assert r["allow"] is False and r["reason"] == "dev-circuit-breaker", r


def test_after_sent_backoff_grows_and_caps():
    now = ms(10)
    st = {}
    st = bc.after_sent(st, {"kind": "proactive"}, {"now": now, "frequency": "normal"})
    assert st["unanswered"] == 1 and st["nextAllowedAt"] == now + 30 * 60 * 1000, st
    # 连续未回，退避线性增大，封顶 90 分钟
    for _ in range(4):
        st = bc.after_sent(st, {"kind": "proactive"}, {"now": now, "frequency": "normal"})
    assert st["unanswered"] == 5, st
    assert st["nextAllowedAt"] <= bc.defer_to_window(now + bc.MAX_BACKOFF_MS), st
    # 第 5 次未回时 delay=30*(1+4*0.5)=90min
    st6 = bc.after_sent(st, {"kind": "proactive"}, {"now": now, "frequency": "normal"})
    assert st6["nextAllowedAt"] - now <= 90 * 60 * 1000, st6


def test_user_message_resets():
    now = ms(10)
    st = {"unanswered": 3, "nextAllowedAt": now + 900_000}
    st2 = bc.user_message(st, now=now)
    assert st2["unanswered"] == 0 and st2["nextAllowedAt"] == 0 and st2["lastUserReplyAt"] == now, st2


def test_next_active_start_rolls_to_morning():
    # 23:30 之后不在窗口内 -> 顺延到次日 08:00
    nxt = bc.next_active_start(ms(23, 30))
    lt = datetime.datetime.fromtimestamp(nxt / 1000)
    assert (lt.hour, lt.minute) == (8, 0), lt
    assert lt.day == 30, lt
