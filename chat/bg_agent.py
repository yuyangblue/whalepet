# -*- coding: utf-8 -*-
"""主动陪伴后台调度（R7-2 / P13-2）。

在 sidecar 内起低频线程：按 `bg_cadence` 节奏 + 真实学习数据(facts) 决定是否开口。
开口分三类：①早安/晚安（greet_due，每日一次，模型按人格+记忆生成）；②主动陪聊（pick_topic
从待办/课程/逾期/复习/打卡/错题/目标/闲聊挑话题）。生成结果写 chat.db 并推 event_bus（前端展示）。
纯逻辑 tick 可注入 generator/greeting/presence/study_hub/store/event_bus，便于确定性测试。
"""
from __future__ import annotations

import datetime
import json
import os
import re
import threading
import time
from pathlib import Path

from chat import bg_cadence as bc
from core.file_lock import InterProcessLock


class BgAgent:
    def __init__(self, app_dir, event_bus, send_hub=None, study_hub=None, store=None,
                 tick_ms=5 * 60 * 1000, generator=None, presence_fn=None, greeting_fn=None):
        self.app_dir = Path(app_dir)
        self.event_bus = event_bus
        self.send_hub = send_hub
        self.study_hub = study_hub
        self.store = store
        self.tick_ms = int(tick_ms)
        self.enabled = True
        self._generator = generator or self._generate_llm
        self._greeting = greeting_fn or self._generate_greet
        self._presence_fn = presence_fn or self._default_presence
        self._lock = threading.Lock()
        raw = self._load_state()
        self.state = bc.normalize_state(raw)
        self.greet_state = raw.get("greet") if isinstance(raw.get("greet"), dict) else {}
        self.said = raw.get("said") if isinstance(raw.get("said"), list) else []
        self.care_state = raw.get("care") if isinstance(raw.get("care"), dict) else {}
        self._stop = threading.Event()
        self._thread = None

    # ---------- 状态持久化 ----------
    def _state_path(self):
        return self.app_dir / "bg_state.json"

    def _load_state(self):
        try:
            data = json.loads(self._state_path().read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:  # noqa: BLE001
            return {}

    def _save_state(self):
        payload = dict(self.state)
        payload["greet"] = self.greet_state
        payload["said"] = self.said[-40:]
        payload["care"] = self.care_state
        try:
            self._state_path().write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass

    def _data_json(self):
        try:
            return json.loads((self.app_dir / "data.json").read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}

    # ---------- presence（旧版阈值：idle<5min 在座 / <30min 离开 / 否则睡）----------
    def _default_presence(self):
        try:
            import ctypes

            class _LastInputInfo(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

            info = _LastInputInfo()
            info.cbSize = ctypes.sizeof(info)
            if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
                idle = (ctypes.windll.kernel32.GetTickCount() - info.dwTime) / 1000.0
                if idle >= 1800:
                    return "sleep"
                if idle >= 300:
                    return "away"
        except Exception:  # noqa: BLE001
            pass
        return "atDesk"

    def presence(self):
        try:
            return str(self._presence_fn() or "atDesk")
        except Exception:  # noqa: BLE001
            return "atDesk"

    def _idle_min(self, now):
        last = max(int(self.state.get("lastUserReplyAt") or 0), int(self.state.get("lastProactiveAt") or 0))
        if not last:
            return 999.0
        return max(0.0, (now - last) / 60000.0)

    # ---------- 学习数据快照 → pick_topic 需要的事实 ----------
    def _facts(self, now):
        lt = time.localtime(now / 1000.0)
        today = "%04d-%02d-%02d" % (lt.tm_year, lt.tm_mon, lt.tm_mday)
        facts = {"today": today, "h": lt.tm_hour, "mm": lt.tm_min, "idleMin": self._idle_min(now)}
        try:
            st = self.study_hub.full_state() if self.study_hub else None
        except Exception:  # noqa: BLE001
            st = None
        if not isinstance(st, dict):
            return facts
        nowd = st.get("now") if isinstance(st.get("now"), dict) else {}
        facts["today"] = str(nowd.get("date") or today)
        todos = [t for t in (st.get("todos") or []) if isinstance(t, dict)]
        opens = [t for t in todos if not t.get("done")]
        facts["openTodos"] = [{"text": t.get("text"), "id": t.get("id")} for t in opens]
        facts["overdue"] = [
            {"text": t.get("text"), "id": t.get("id")}
            for t in opens
            if str(t.get("date") or "") and str(t.get("date")) < facts["today"]
        ]
        for t in opens:
            hm = self._hm_of(t)
            if hm and str(t.get("date") or "") == facts["today"]:
                facts["soonTodo"] = {"text": t.get("text"), "id": t.get("id"), "hm": hm}
                break
        for d in (st.get("dues") or []):
            if isinstance(d, dict):
                try:
                    diff = float(d.get("diff"))
                except (TypeError, ValueError):
                    diff = None
                if diff is not None and 0 <= diff <= 3:
                    facts["dueSoon"] = {"name": d.get("name"), "diff": int(diff)}
                    break
        rp = st.get("reviewPlans")
        items = rp.get("items") if isinstance(rp, dict) else (rp if isinstance(rp, list) else [])
        ro = [r for r in items if isinstance(r, dict) and not r.get("done")
              and str(r.get("date") or "") and str(r.get("date")) < facts["today"]]
        rt = [r for r in items if isinstance(r, dict) and not r.get("done")
              and str(r.get("date") or "") == facts["today"]]
        if ro:
            facts["reviewOverdue"] = [{"text": self._review_text(r), "id": r.get("id"), "date": r.get("date")} for r in ro]
        if rt:
            facts["reviewToday"] = [{"text": self._review_text(r), "id": r.get("id")} for r in rt]
        cks = [c for c in (st.get("checkinTasks") or []) if isinstance(c, dict)]
        if cks:
            done = len([c for c in cks if c.get("done")])
            facts["ckDone"] = done
            facts["ckTotal"] = len(cks)
            facts["pendingCk"] = [{"text": c.get("name")} for c in cks if not c.get("done")]
        mk = [m for m in (st.get("mistakes") or []) if isinstance(m, dict) and not m.get("archived")]
        if mk:
            facts["mistakes"] = len(mk)
        for g in (st.get("goals") or []):
            if isinstance(g, dict) and g.get("status") != "done":
                steps = [s for s in (g.get("steps") or []) if isinstance(s, dict)]
                step = next((s.get("text") for s in steps if not s.get("done")), None)
                if step:
                    facts["goal"] = {"title": g.get("title"), "id": g.get("id"), "step": step}
                break
        return facts

    @staticmethod
    def _hm_of(t):
        m = re.match(r"^\d{4}-\d{2}-\d{2}T(\d{2}:\d{2})", str(t.get("at") or ""))
        return m.group(1) if m else ""

    @staticmethod
    def _review_text(r):
        return (str(r.get("subject") or "") + " " + str(r.get("chapter") or "")).strip()

    # ---------- 生成（默认走 chat_send_hub 模型；测试可注入）----------
    def _generate_llm(self, facts, topic):
        if not self.send_hub:
            return ""
        try:
            base, model, key = self.send_hub._cfg()
            if not key:
                return ""
            if topic.get("kind") == "casual":
                q = "现在随口和主人搭句话"
                prompt = ("现在用一句自然口语（不超过30字，不要 markdown/旁白/分点）和主人随口聊一句，"
                          "像你本人随口说的一句话；只输出这句。")
            else:
                fact = topic.get("fact") or ""
                hint = topic.get("hint") or ""
                q = fact
                prompt = ("现在想主动和主人说一句。背景：%s。%s。用一句自然口语（不超过35字，"
                          "不要 markdown/旁白/清单）说出来，别像系统提醒、别说教；只输出这句。" % (fact, hint))
            data = self.send_hub._post(
                base + "/chat/completions", key,
                {"model": model,
                 "messages": [{"role": "system", "content": self.send_hub._system(q)},
                              {"role": "user", "content": prompt}],
                 "stream": False},
                timeout=60,
            )
            return str(data["choices"][0]["message"]["content"] or "").strip()[:90]
        except Exception:  # noqa: BLE001
            return ""

    def _generate_greet(self, kind):
        if not self.send_hub:
            return ""
        try:
            base, model, key = self.send_hub._cfg()
            if not key:
                return ""
            tail = ("给主人道早安：可关心昨晚睡得好不好/今天安排/提醒吃早饭，别说教别列清单"
                    if kind == "morning" else "给主人道晚安：关心别熬太晚，语气亲近自然，别说教别列待办")
            prompt = ("现在用一句自然口语（不超过35字，不要 markdown/引号/名字前缀/动作旁白）" + tail + "；只输出这句。")
            data = self.send_hub._post(
                base + "/chat/completions", key,
                {"model": model,
                 "messages": [{"role": "system", "content": self.send_hub._system("早安问候 " if kind == "morning" else "晚安问候 ")},
                              {"role": "user", "content": prompt}],
                 "stream": False},
                timeout=60,
            )
            return str(data["choices"][0]["message"]["content"] or "").strip()[:80]
        except Exception:  # noqa: BLE001
            return ""

    # ---------- 落库 + 事件 ----------
    def _store(self):
        if self.store is None:
            from chat.chat_store import ChatStore
            self.store = ChatStore(self.app_dir / "chat.db")
        return self.store

    def _record(self, text, kind, now):
        at = datetime.datetime.fromtimestamp(now / 1000.0).isoformat(timespec="seconds")
        try:
            self._store().append([{"role": "pet", "text": text, "at": at}])
        except Exception:  # noqa: BLE001
            pass
        ev = {"type": "bg", "kind": kind, "text": text, "at": now}
        if self.event_bus:
            self.event_bus.emit(ev)
        return ev

    # ---------- 情感关心（旧版：负向情绪 + 距上次聊天≥2h + 在座 + 每天≤4次/间隔45min）----------
    def _care(self, now, facts):
        if not self.state.get("lastUserReplyAt"):
            return None
        data = self._data_json()
        level = bc.user_affect_level(data.get("user"), now)
        crisis = level == "severe"
        if not crisis:
            if not level:
                return None
            day = facts.get("today")
            cs = self.care_state if isinstance(self.care_state, dict) else {}
            if cs.get("day") != day:
                cs = {"day": day, "count": 0, "lastAt": 0}
            if int(cs.get("count") or 0) >= 4:
                return None
            if now - int(cs.get("lastAt") or 0) < 45 * 60000:
                return None
            if self._idle_min(now) < 120:
                return None
            if self.presence() != "atDesk":
                return None
        clue = "主人刚才表达了很痛苦的信号" if crisis else "主人最近好像有点低落"
        text = str(self._generator(facts, {"kind": "care", "fact": clue,
                                           "hint": "用一句温柔克制的关心，别追问、别说教、别列清单"}) or "").strip()
        if not text:
            return None
        if not crisis:
            cs["count"] = int(cs.get("count") or 0) + 1
            cs["lastAt"] = int(now)
            self.care_state = cs
            self._save_state()
        return self._record(text, "care", now)

    def _companion_cfg(self):
        try:
            data = self._data_json()
        except Exception:  # noqa: BLE001
            data = {}
        cfg = data.get("companion") if isinstance(data.get("companion"), dict) else {}
        mode = cfg.get("mode") if cfg.get("mode") in ("active", "normal", "quiet") else "normal"
        return {
            "enabled": cfg.get("enabled", True) is not False,
            "mode": mode,
            "quietStart": str(cfg.get("quietStart") or ""),
            "quietEnd": str(cfg.get("quietEnd") or ""),
            "greetMorning": cfg.get("greetMorning", True) is not False,
            "greetNight": cfg.get("greetNight", True) is not False,
        }

    def _quiet_now(self, now_ms):
        cfg = self._companion_cfg()

        def to_min(value):
            m = re.match(r"^(\d{1,2}):(\d{2})$", str(value or "").strip())
            return int(m.group(1)) * 60 + int(m.group(2)) if m else None

        a = to_min(cfg["quietStart"])
        b = to_min(cfg["quietEnd"])
        if a is None or b is None or a == b:
            return False
        cur = bc.minutes_of(now_ms)
        return (a <= cur < b) if a < b else (cur >= a or cur < b)

    # ---------- 单次 tick ----------
    def tick_once(self, now_ms=None):
        if not self.enabled:
            return None
        now = int(now_ms if now_ms is not None else time.time() * 1000)
        with self._lock:
            pres = self.presence()
            facts = self._facts(now)
            cfg = self._companion_cfg()
            # 主开关：关掉后早安/晚安、情感关心和主动陪聊都不再触发（仍正常回应用户消息）
            if not cfg["enabled"]:
                return None
            quiet = self._quiet_now(now)
            # ① 早安 / 晚安（每日一次，按开关与免打扰）
            gk = bc.greet_due(self.greet_state, {},
                              {"present": pres == "atDesk", "quiet": quiet, "dayKey": facts.get("today")},
                              now_ms=now)
            if gk == "morning" and not cfg["greetMorning"]:
                gk = ""
            if gk == "night" and not cfg["greetNight"]:
                gk = ""
            if gk:
                text = str(self._greeting(gk) or "").strip()
                if text:
                    self.greet_state["m" if gk == "morning" else "n"] = facts.get("today")
                    self._save_state()
                    return self._record(text, gk, now)
                # 早安/晚安生成失败（如未配模型）则本 tick 继续尝试主动陪聊，不阻断
            # ② 情感关心（负向情绪才关心）
            cev = self._care(now, facts)
            if cev:
                return cev
            # ③ 主动陪聊（节奏 + 免打扰 + 真实数据挑话题）
            d = bc.decision({"kind": "proactive", "circuitKey": "proactive"}, self.state,
                            {"presence": pres, "now": now, "frequency": cfg["mode"], "dnd": quiet}, now=now)
            if not d["allow"]:
                return None
            topic = bc.pick_topic(facts, {"said": self.said})
            if topic is None:
                return None
            text = str(self._generator(facts, topic) or "").strip()
            if not text:
                return None
            self.state = bc.after_sent(self.state, {"kind": "proactive", "circuitKey": "proactive"},
                                       {"now": now, "frequency": cfg["mode"]})
            self.said = (self.said + [topic["topic"]])[-40:]
            self._save_state()
            return self._record(text, "chat", now)

    def force(self, kind="chat"):
        now = int(time.time() * 1000)
        text = str(self._generator(self._facts(now), {"kind": "casual", "topic": "casual:force",
                                                       "fact": "", "hint": ""}) or "").strip()
        if not text:
            return None
        return self._record(text, kind, now)

    def on_user_message(self, now_ms=None, text=""):
        with self._lock:
            self.state = bc.user_message(self.state, now_ms)
            self._save_state()
        if not text:
            return None
        # 即时情绪关键词更新（对齐旧 app.js userAffectKeyword），跨进程锁保护 data.json
        try:
            path = self.app_dir / "data.json"
            with InterProcessLock(self.app_dir / "data.json.lock"):
                data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
                if not isinstance(data, dict):
                    data = {}
                updated = bc.user_affect_keyword(text, data.get("user"), now_ms)
                if updated is None:
                    return None
                data["user"] = updated
                tmp = path.with_suffix(".json.tmp")
                tmp.write_text(json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")
                os.replace(tmp, path)
                return updated
        except Exception:  # noqa: BLE001
            return None

    def status(self):
        return {"enabled": self.enabled, "presence": self.presence(), "state": self.state}

    # ---------- 线程 ----------
    def _loop(self):
        if self._stop.wait(20):
            return
        while not self._stop.is_set():
            try:
                self.tick_once()
            except Exception:  # noqa: BLE001
                pass
            if self._stop.wait(self.tick_ms):
                break

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="bg-agent", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
