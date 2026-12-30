# -*- coding: utf-8 -*-
"""主动陪伴节奏状态机（移植自旧前端 pure.js v275 rhythm*）。

纯函数层：只决定「现在能不能开口、走哪个出口」，不生成文案、不碰 DOM/DB/网络。
供 sidecar 后台陪伴调度使用，也便于单测确定性验证。
"""
from __future__ import annotations

import re
import time

PROTECT_MS = 5 * 60 * 1000
BASE_MS = {"active": 15 * 60 * 1000, "normal": 30 * 60 * 1000, "quiet": float("inf")}
MAX_UNANSWERED = 6
MAX_BACKOFF_MS = 90 * 60 * 1000
CIRCUIT_PER_DAY_KIND = 60
# 白天到睡前连续陪伴；[起, 止) 分钟。8:00–23:00。
ACTIVE_WINDOWS = [(8 * 60, 23 * 60)]


def normalize_state(state):
    s = state if isinstance(state, dict) else {}
    circ = s.get("circuit") if isinstance(s.get("circuit"), dict) else {}
    return {
        "unanswered": max(0, int(s.get("unanswered") or 0)),
        "nextAllowedAt": int(s.get("nextAllowedAt") or 0),
        "pausedUntilUserReply": bool(s.get("pausedUntilUserReply")),
        "mutedUntil": int(s.get("mutedUntil") or 0),
        "lastProactiveAt": int(s.get("lastProactiveAt") or 0),
        "lastUserReplyAt": int(s.get("lastUserReplyAt") or 0),
        "lastTopicKey": str(s.get("lastTopicKey") or ""),
        "dayKey": str(s.get("dayKey") or ""),
        "circuit": {str(k): int(v or 0) for k, v in circ.items()},
    }


def day_key(now_ms):
    lt = time.localtime(int(now_ms) / 1000.0)
    return "%04d-%02d-%02d" % (lt.tm_year, lt.tm_mon, lt.tm_mday)


def minutes_of(now_ms):
    lt = time.localtime(int(now_ms) / 1000.0)
    return lt.tm_hour * 60 + lt.tm_min


def in_active_window(now_ms):
    m = minutes_of(now_ms)
    return any(lo <= m < hi for lo, hi in ACTIVE_WINDOWS)


def next_active_start(now_ms):
    lt = time.localtime(int(now_ms) / 1000.0)
    m = lt.tm_hour * 60 + lt.tm_min
    for lo, _hi in ACTIVE_WINDOWS:
        if m < lo:
            base = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, lo // 60, lo % 60, 0, 0, 0, -1))
            return int(base * 1000)
    base = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + 1, 8, 0, 0, 0, 0, -1))
    return int(base * 1000)


def defer_to_window(ts):
    t = int(ts) if ts else int(time.time() * 1000)
    return t if in_active_window(t) else next_active_start(t)


def user_message(state, now=None):
    s = normalize_state(state)
    at = int(now if now is not None else time.time() * 1000)
    s["unanswered"] = 0
    s["nextAllowedAt"] = 0
    s["pausedUntilUserReply"] = False
    s["lastUserReplyAt"] = at
    return s


def after_sent(state, event=None, context=None):
    s = normalize_state(state)
    e = event if isinstance(event, dict) else {}
    c = context if isinstance(context, dict) else {}
    now = int(c.get("now") or e.get("at") or time.time() * 1000)
    counts = e.get("countsResponse", True) is not False and (
        e.get("kind") in ("proactive", "suggest", "care", "nonurgent_qq")
        or e.get("expectReply") is True
    )
    s["lastProactiveAt"] = now
    if e.get("topicKey"):
        s["lastTopicKey"] = str(e.get("topicKey"))
    if counts:
        s["unanswered"] += 1
        s["pausedUntilUserReply"] = False
        freq = "active" if c.get("frequency") == "active" else "normal"
        base = BASE_MS[freq]
        steps = min(max(0, s["unanswered"] - 1), 4)
        delay = min(MAX_BACKOFF_MS, base * (1 + steps * 0.5))
        s["nextAllowedAt"] = defer_to_window(now + delay)
    dk = day_key(now)
    if s["dayKey"] != dk:
        s["dayKey"] = dk
        s["circuit"] = {}
    bucket = str(e.get("circuitKey") or e.get("kind") or "proactive")
    s["circuit"][bucket] = int(s["circuit"].get(bucket) or 0) + 1
    return s


def decision(event=None, state=None, context=None, now=None):
    e = event if isinstance(event, dict) else {}
    c = context if isinstance(context, dict) else {}
    now = int(now if now is not None else (c.get("now") or e.get("at") or time.time() * 1000))
    s = normalize_state(state)
    freq = c.get("frequency")
    if freq not in ("active", "quiet"):
        freq = "normal"

    def deny(reason, channel="silent"):
        return {"allow": False, "channel": channel, "reason": reason, "state": s}

    def allow(channel="bubble", reason="allow"):
        return {"allow": True, "channel": channel, "reason": reason, "state": s}

    if e.get("kind") == "crisis" or e.get("priority") == "P0_CRISIS":
        return allow("bubble", "crisis-exempt")
    if e.get("kind") == "transaction" or e.get("priority") in ("P0", "P1"):
        return allow("silent" if e.get("silent") else "notify", "transaction-exempt")
    if e.get("kind") in ("direct", "result") or e.get("expectUser") is True:
        return allow("bubble", "direct-response")

    if freq == "quiet":
        return deny("quiet-mode")
    if c.get("muted") is True or s["mutedUntil"] > now:
        return deny("muted")
    if c.get("focusing") is True:
        return deny("focusing")
    if c.get("presence") in ("away", "sleep"):
        return deny("presence-" + str(c.get("presence")))
    if c.get("fullscreen") is True or c.get("game") is True or c.get("video") is True:
        return deny("fullscreen-or-immersive")
    if c.get("dnd") is True:
        return deny("dnd")
    if not in_active_window(now):
        return deny("outside-active-hours")
    if s["lastUserReplyAt"] and now - s["lastUserReplyAt"] < PROTECT_MS:
        return deny("dialog-protection")
    if s["nextAllowedAt"] > now:
        return deny("backoff", "silent")
    if c.get("topicDuplicate") is True or (
        e.get("topicKey") and c.get("activeTopicKey") == e.get("topicKey") and c.get("topicLocked") is True
    ):
        return deny("duplicate-topic")
    dk = day_key(now)
    bucket = e.get("circuitKey") or e.get("kind")
    day_count = int(s["circuit"].get(str(bucket)) or 0) if s["dayKey"] == dk else 0
    if day_count >= CIRCUIT_PER_DAY_KIND:
        return deny("dev-circuit-breaker", "error")
    return allow("bubble", "ready")


def _t_of(x):
    return str((x or {}).get("text") or "")[:26]


def _join_names(xs, n=3):
    out = []
    for x in (xs or [])[:n]:
        v = x if isinstance(x, str) else _t_of(x)
        if v:
            out.append(v)
    return "、".join(out)


def pick_topic(facts=None, opts=None):
    """移植自 pure.js proactivePick：按真实学习数据挑主动话题，prio 越小越优先。"""
    facts = facts or {}
    opts = opts or {}
    said = opts.get("said") or []
    tk = str(facts.get("today") or "")
    h = facts.get("h")
    h = int(h) if isinstance(h, (int, float)) else time.localtime().tm_hour
    slot = facts.get("slot")
    if not isinstance(slot, (int, float)):
        slot = (h * 60 + int(facts.get("mm") or 0)) // 180
    cands = []

    def add(prio, topic, fact, hint):
        if not topic or topic in said:
            return
        cands.append({"kind": "study", "prio": prio, "topic": topic, "fact": fact or "", "hint": hint or ""})

    st = facts.get("soonTodo")
    if st and (st.get("text") or st.get("id")):
        hm = ("（%s 到点）" % st["hm"]) if st.get("hm") else ""
        add(1, "todo:%s:%s:%s" % (st.get("id") or _t_of(st), tk, st.get("hm") or ""),
            "待办「%s」%s" % (_t_of(st), hm), "这条待办快到点了，可以顺带推一下")
    uc = facts.get("upcomingClass")
    if uc and uc.get("name"):
        if uc.get("left") is not None:
            try:
                lead = "还有约 %d 分钟上课" % int(uc["left"])
            except (TypeError, ValueError):
                lead = "快上课了"
        else:
            lead = "快上课了"
        place = ("（%s）" % str(uc["place"])[:16]) if uc.get("place") else ""
        add(2, "class:%s:%s:%s" % (uc["name"], uc.get("start") or "", tk),
            "今天 %s 的课「%s」%s" % (uc.get("start") or "稍后", str(uc["name"])[:20], place), lead)
    od = (facts.get("overdue") or [None])[0]
    if h >= 9 and od and (od.get("text") or od.get("id")):
        add(3, "overdue:%s:%s" % (od.get("id") or _t_of(od), tk),
            "过期还没勾掉的待办「%s」" % _t_of(od), "已经拖过日期了，别催太凶，轻轻提一句")
    ds = facts.get("dueSoon")
    if ds and ds.get("name"):
        try:
            diff = float(ds.get("diff"))
        except (TypeError, ValueError):
            diff = None
        if diff is not None and 0 <= diff <= 3:
            add(4, "due:%s:%s" % (str(ds["name"])[:20], tk),
                "倒数日「%s」%s" % (str(ds["name"])[:20], "就是今天" if diff == 0 else "还有 %d 天" % diff),
                "日子近了，可以提一句准备")
    rp = (facts.get("reviewOverdue") or [None])[0]
    if h >= 8 and rp and (rp.get("text") or rp.get("id")):
        add(3, "review-overdue:%s:%s" % (rp.get("id") or _t_of(rp), tk),
            "学习计划「%s」已经逾期%s" % (_t_of(rp), ("（%s）" % rp["date"]) if rp.get("date") else ""),
            "这条学习计划还没完成，轻轻提醒主人别拖")
    rt = (facts.get("reviewToday") or [None])[0]
    if h >= 8 and rt and (rt.get("text") or rt.get("id")):
        add(6, "review-today:%s:%s" % (rt.get("id") or _t_of(rt), tk),
            "今天的学习计划「%s」还没完成" % _t_of(rt), "提醒主人今天先做一小步")
    opens = facts.get("openTodos") or []
    if h >= 9 and opens:
        names = ("：" + _join_names(opens, 2)) if _join_names(opens, 2) else ""
        add(6, "todos:%s:%d" % (tk, len(opens)), "还有 %d 条待办没勾%s" % (len(opens), names),
            "挑一条提一下就行，别把清单全念出来")
    pend = facts.get("pendingCk") or []
    ck_total = facts.get("ckTotal")
    if h >= 12 and (pend or (isinstance(ck_total, (int, float)) and ck_total > 0)):
        done = int(facts.get("ckDone") or 0)
        tot = int(ck_total) if isinstance(ck_total, (int, float)) else done + len(pend)
        if pend:
            names = ("：" + _join_names(pend, 2)) if _join_names(pend, 2) else ""
            add(7, "ck:%s:%d/%d" % (tk, done, tot),
                "打卡还差 %d 个%s（已完成 %d/%d）" % (len(pend), names, done, tot), "今天打卡还没收尾")
    mk = facts.get("mistakes") or 0
    if h >= 10 and isinstance(mk, (int, float)) and mk > 0:
        add(8, "mk:%s:%d" % (tk, int(mk)), "错题本今天有 %d 道到期该复习" % int(mk), "错题复习提醒")
    g = facts.get("goal")
    if h >= 10 and g and g.get("title") and g.get("step"):
        add(9, "goal:%s:%s" % (g.get("id") or g["title"], str(g["step"])[:24]),
            "目标「%s」下一步还没做：%s" % (str(g["title"])[:20], str(g["step"])[:30]),
            "只要推一下下一步的小动作")
    idle_need = opts.get("idleCasualMin") or 20
    if isinstance(facts.get("idleMin"), (int, float)) and facts["idleMin"] >= idle_need:
        ck2 = "casual:%s:%d" % (tk, int(slot))
        if ck2 not in said:
            cands.append({"kind": "casual", "prio": 5, "topic": ck2, "fact": "", "hint": ""})
    if cands:
        cands.sort(key=lambda x: x["prio"])
        return cands[0]
    return None


def _hm(s, fallback):
    m = re.match(r"^(\d{1,2}):(\d{2})$", str(s if s is not None else "").strip())
    if not m:
        return fallback
    hh = int(m.group(1))
    mi = int(m.group(2))
    if hh < 0 or hh > 23 or mi < 0 or mi > 59:
        return fallback
    return hh * 60 + mi


def greet_due(state=None, cfg=None, ctx=None, now_ms=None):
    """移植自 pure.js greetDue：返回 '' / 'morning' / 'night'（每日一次去重）。"""
    cfg = cfg if isinstance(cfg, dict) else {}
    ctx = ctx if isinstance(ctx, dict) else {}
    if ctx.get("quiet") or not ctx.get("present"):
        return ""
    t = int((now_ms if now_ms is not None else time.time() * 1000) / 1000.0)
    lt = time.localtime(t)
    minutes = lt.tm_hour * 60 + lt.tm_min
    day = ctx.get("dayKey") or ("%04d-%02d-%02d" % (lt.tm_year, lt.tm_mon, lt.tm_mday))
    st = state if isinstance(state, dict) else {}
    if cfg.get("morning", True) is not False and st.get("m") != day and st.get("lastM") != day:
        mf = _hm(ctx.get("morningFrom"), 7 * 60)
        mt = _hm(ctx.get("morningTo"), 11 * 60)
        if mf <= minutes < mt:
            return "morning"
    if cfg.get("night", True) is not False and st.get("n") != day and st.get("lastN") != day:
        nf = _hm(ctx.get("nightFrom"), 22 * 60 + 30)
        nt = _hm(ctx.get("nightTo"), 23 * 60 + 30)
        in_night = (minutes >= nf and minutes < nt) if nt > nf else (minutes >= nf or minutes < nt)
        if in_night:
            return "night"
    return ""


# ---------- 用户即时情绪（移植自 app.js userAffect*） ----------
USER_AFFECT_DECAY_H = 6.0
_KEYWORD_RULES = (
    (re.compile(r"不想活|想死|自杀|活不下去|结束生命|伤害自己"),
     {"valence": -0.95, "distress": 0.95, "energy": 0.2, "confidence": 0.9}),
    (re.compile(r"崩溃|撑不住|快疯了|难受死|想哭|压力好大|特别焦虑|整晚睡不着"),
     {"valence": -0.65, "distress": 0.55, "energy": 0.3, "confidence": 0.65}),
    (re.compile(r"好累|累死|烦死|不开心|有点丧|没精神"),
     {"valence": -0.4, "distress": 0.25, "energy": 0.35, "confidence": 0.5}),
    (re.compile(r"太好了|好开心|顺利|搞定了|舒服"),
     {"valence": 0.45, "distress": 0.0, "energy": 0.7, "confidence": 0.5}),
)


def _clamp(v, lo, hi):
    try:
        n = float(v)
    except (TypeError, ValueError):
        n = 0.0
    return max(lo, min(hi, n))


def user_affect_norm(u):
    u = u if isinstance(u, dict) else {}
    return {
        "valence": _clamp(u.get("valence"), -1.0, 1.0),
        "energy": _clamp(u.get("energy", 0.5), 0.0, 1.0),
        "distress": _clamp(u.get("distress"), 0.0, 1.0),
        "confidence": _clamp(u.get("confidence"), 0.0, 1.0),
        "source": str(u.get("source") or "none"),
        "evidence": str(u.get("evidence") or "")[:60],
        "at": str(u.get("at") or ""),
        "lastChatAt": max(0, int(u.get("lastChatAt") or 0)),
    }


def user_affect(u, now_ms=None):
    """带 6 小时半衰期衰减的用户情绪快照。"""
    out = user_affect_norm(u)
    try:
        at = time.mktime(time.strptime(out["at"][:19], "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, TypeError):
        return out
    now = (now_ms if now_ms is not None else time.time() * 1000) / 1000.0
    age_h = max(0.0, (now - at) / 3600.0)
    if age_h < 0.1:
        return out
    f = 0.5 ** (age_h / USER_AFFECT_DECAY_H)
    out["valence"] *= f
    out["distress"] *= f
    out["energy"] = 0.5 + (out["energy"] - 0.5) * f
    out["confidence"] *= f
    return out


def user_affect_level(u, now_ms=None):
    a = user_affect(u, now_ms)
    if a["distress"] >= 0.8:
        return "severe"
    if a["distress"] >= 0.45 or a["valence"] <= -0.35:
        return "low"
    return ""


def user_affect_keyword(text, current=None, now_ms=None):
    """按用户原话关键词即时更新情绪；返回新的 user 对象或 None（无匹配/被新鲜 LLM 判断保护）。"""
    t = str(text or "")
    hit = None
    for pattern, fields in _KEYWORD_RULES:
        if pattern.search(t):
            hit = fields
            break
    if not hit:
        return None
    cur = user_affect(current, now_ms)
    fresh_llm = (cur["source"] == "llm" and cur["confidence"] >= 0.7 and cur["at"]
                 and (now_ms if now_ms is not None else time.time() * 1000)
                 - time.mktime(time.strptime(cur["at"][:19], "%Y-%m-%dT%H:%M:%S")) * 1000
                 < 30 * 60000)
    if fresh_llm and hit["distress"] < 0.8:
        return cur
    out = dict(hit)
    out["evidence"] = t[:40]
    out["source"] = "keyword"
    out["at"] = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(
        (now_ms if now_ms is not None else time.time() * 1000) / 1000.0))
    out["lastChatAt"] = cur["lastChatAt"]
    return user_affect_norm(out)
