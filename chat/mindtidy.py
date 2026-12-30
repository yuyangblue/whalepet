# -*- coding: utf-8 -*-
"""记忆整理（mindtidy）核心：把模型输出的 JSON 补丁安全合并进 data.json 的记忆/画像/表达层。

设计原则（对齐旧版 app.js v280）：不可变内核与画像的姓名/城市/学校/专业绝不改；
只合并 记忆条目(add/update/delete) + core 的数组/概述 + persona 表达层 tone/cling/extra。
这里是纯函数层，便于确定性单测；真正的 LLM 调用/落盘/调度在 MindTidy 封装里。
"""
from __future__ import annotations

import copy
import datetime
import json
import re
import secrets
import threading
from pathlib import Path

MEM_KINDS = ("fact", "preference", "episode", "promise", "legacy")
MEM_MAX = 80
PERSONA_TONES = ("warm", "calm", "cool")
CORE_ARRAY_KEYS = ("traits", "interests", "goals", "habits", "current", "preferences", "taboos")
# 内核身份字段，绝不因整理而改
PROTECTED_CORE = ("name", "city", "school", "major")

MIND_TIDY_PROMPT = "\n".join([
    "你是桌宠「糯米」。现在是夜里没人打扰的时候，你在整理自己的手账：把最近聊天和学习记录里真正值得长期记住的东西，"
    "整理进你的长期记忆、画像和性格设定。这件事不用工具、不能查新数据，下面材料是全部依据；没把握宁可不写，绝不编造。",
    "只做这几类：",
    "1) add：明确说过、反复出现、以后还有用的稳定事实/偏好/正在做的事/约定。不要记寒暄、一次性情绪、你自己说的话。",
    "2) update：现有记忆里过时/不准确/能更完整的条目，给 from（现有原句或能唯一命中的片段）和 to（改好的完整一句，≤40字）。",
    "3) delete：明显错记、与主人说法矛盾或已过期的条目，给 text（原句或唯一片段）和 reason。",
    "4) core：画像数组只写新增短词（各 0-4 个），summary 仅在现有概述明显不准/太空时给（≤80字）。不要改姓名/城市/学校/专业。",
    "5) persona：表达层 tone(warm/calm/cool)/cling(0/1/2)/extra(≤300字) 可据相处调整，改了给 why。绝不改内核。",
    "6) mood_delta：本次可微调即时情绪，给 joy/arousal(-100~100)、intimacy/trust(0~100) 的增量，幅度小、没把握给 0 或缺省。",
    "每类最多 3 条；没有就空数组/空对象。只输出严格 JSON，不要 markdown、不要解释。格式：",
    '{"add":[{"text":"","kind":"fact|preference|episode|promise","tags":[],"importance":3}],'
    '"update":[{"from":"","to":""}],"delete":[{"text":"","reason":""}],'
    '"core":{"summary":"","traits":[],"interests":[],"goals":[],"habits":[],"current":[],"preferences":[],"taboos":[]},'
    '"persona":{"tone":"","cling":null,"extra":"","why":""},'
    '"mood_delta":{"joy":0,"arousal":0,"intimacy":0,"trust":0}}',
])


def _trim(value, n):
    return re.sub(r"\s+", " ", str(value or "")).strip()[:n]


def _tokens(text):
    clean = re.sub(r"[^\u4e00-\u9fa5a-z0-9]+", " ", str(text or "").lower()).strip()
    out = set()
    for part in clean.split():
        if not part:
            continue
        if re.fullmatch(r"[a-z0-9]+", part) or len(part) == 1:
            out.add(part)
        else:
            for i in range(len(part) - 1):
                out.add(part[i:i + 2])
    return out


def _similar(a, b):
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False
    if a == b:
        return True
    neg = lambda s: bool(re.search(r"不|没|别|无", s))
    if neg(a) != neg(b):
        return False
    hit = len(ta & tb)
    return hit / float(len(ta) + len(tb) - hit) >= 0.82


def _mem_items(mem):
    return [dict(x) for x in (mem.get("items") or []) if isinstance(x, dict)]


def apply_patch(data, patch, now_iso=""):
    """把 patch 安全合并进 data，返回 (new_data, changes, memory_md)。不修改入参。"""
    out = copy.deepcopy(data) if isinstance(data, dict) else {}
    patch = patch if isinstance(patch, dict) else {}
    if not isinstance(out.get("mem"), dict):
        out["mem"] = {}
    mem = out["mem"]
    core = mem.get("core") if isinstance(mem.get("core"), dict) else {}
    items = _mem_items(mem)
    changes = {"add": 0, "update": 0, "delete": 0, "core": 0, "persona": 0, "skipped": 0}

    for it in patch.get("add") or []:
        if not isinstance(it, dict):
            changes["skipped"] += 1
            continue
        text = _trim(it.get("text"), 80)
        if len(text) < 2 or any(_similar(x.get("text", ""), text) for x in items):
            changes["skipped"] += 1
            continue
        kind = it.get("kind") if it.get("kind") in MEM_KINDS else "fact"
        tags = [_trim(t, 12) for t in (it.get("tags") or []) if _trim(t, 12)][:4]
        try:
            weight = max(1, min(5, int(it.get("importance") or 3)))
        except (TypeError, ValueError):
            weight = 3
        items.append({"id": "m_" + secrets.token_hex(4), "text": text, "kind": kind, "tags": tags,
                      "weight": weight, "confidence": 0.7, "createdAt": now_iso})
        changes["add"] += 1

    for up in patch.get("update") or []:
        if not isinstance(up, dict):
            changes["skipped"] += 1
            continue
        frm = _trim(up.get("from"), 80)
        to = _trim(up.get("to"), 80)
        hits = [x for x in items if frm and frm in str(x.get("text") or "")]
        if len(hits) == 1 and to:
            hits[0]["text"] = to
            changes["update"] += 1
        else:
            changes["skipped"] += 1

    for dl in patch.get("delete") or []:
        if not isinstance(dl, dict):
            changes["skipped"] += 1
            continue
        txt = _trim(dl.get("text"), 80)
        idx = [i for i, x in enumerate(items) if txt and txt in str(x.get("text") or "")]
        if len(idx) == 1:
            items.pop(idx[0])
            changes["delete"] += 1
        else:
            changes["skipped"] += 1

    if len(items) > MEM_MAX:
        items = items[-MEM_MAX:]
    mem["items"] = items

    pc = patch.get("core") if isinstance(patch.get("core"), dict) else {}
    for key in CORE_ARRAY_KEYS:
        vals = pc.get(key)
        if not isinstance(vals, list):
            continue
        existing = core.get(key) if isinstance(core.get(key), list) else []
        for raw in vals:
            v = _trim(raw, 20)
            if v and v not in existing and len(existing) < 20:
                existing.append(v)
                changes["core"] += 1
        core[key] = existing
    summary = _trim(pc.get("summary"), 80)
    if summary:
        core["summary"] = summary
        changes["core"] += 1
    for key in PROTECTED_CORE:
        if key in (mem.get("core") or {}):
            core[key] = (mem.get("core") or {})[key]
    mem["core"] = core

    pp = patch.get("persona") if isinstance(patch.get("persona"), dict) else {}
    persona = out.get("persona") if isinstance(out.get("persona"), dict) else {}
    if pp.get("tone") in PERSONA_TONES:
        persona["tone"] = pp["tone"]
        changes["persona"] += 1
    if pp.get("cling") in (0, 1, 2):
        persona["cling"] = pp["cling"]
        changes["persona"] += 1
    extra = _trim(pp.get("extra"), 300)
    if extra:
        persona["extra"] = extra
        changes["persona"] += 1
    out["persona"] = persona

    mc = patch.get("mood_delta")
    if isinstance(mc, dict):
        mood = out.get("mood") if isinstance(out.get("mood"), dict) else {}
        touched = False
        for key, lo, hi in (("joy", -100, 100), ("arousal", -100, 100), ("intimacy", 0, 100), ("trust", 0, 100)):
            if key in mc:
                try:
                    delta = float(mc.get(key))
                except (TypeError, ValueError):
                    continue
                mood[key] = max(lo, min(hi, float(mood.get(key) or 0) + delta))
                touched = True
        if touched:
            out["mood"] = mood
            changes["mood"] = changes.get("mood", 0) + 1

    return out, changes, build_memory_md(core, items)


def build_memory_md(core, items):
    lines = ["# 长期记忆", ""]
    if isinstance(core, dict):
        summary = str(core.get("summary") or "").strip()
        if summary:
            lines.append("## 画像")
            lines.append(summary)
            lines.append("")
        facts = []
        for key, label in (("traits", "性格"), ("interests", "兴趣"), ("goals", "目标"),
                           ("habits", "习惯"), ("current", "近况"), ("preferences", "偏好"),
                           ("taboos", "禁忌")):
            vals = core.get(key)
            if isinstance(vals, list) and vals:
                facts.append("%s：%s" % (label, "、".join(str(v) for v in vals)))
        if facts:
            lines.append("## 画像细节")
            lines.extend(facts)
            lines.append("")
    lines.append("## 记忆条目")
    if items:
        for it in items:
            lines.append("- [%s] %s" % (it.get("kind") or "fact", it.get("text") or ""))
    else:
        lines.append("（暂无）")
    return "\n".join(lines).rstrip() + "\n"


def _extract_json(text):
    s = str(text or "").strip()
    s = re.sub(r"^```(?:json)?", "", s).strip()
    s = re.sub(r"```$", "", s).strip()
    i = s.find("{")
    j = s.rfind("}")
    if i >= 0 and j > i:
        s = s[i:j + 1]
    return json.loads(s)


class MindTidy:
    """记忆整理调度封装：run 调模型出补丁→apply_patch 合并→落 data.json+memory.md，支持 undo。"""

    def __init__(self, app_dir, send_hub=None, generator=None, now_fn=None):
        self.app_dir = Path(app_dir)
        self.send_hub = send_hub
        self._generator = generator or self._gen_llm
        self._now = now_fn or datetime.datetime.now
        self._lock = threading.Lock()
        self.last = None
        self._stop = threading.Event()
        self._thread = None

    def _data_path(self):
        return self.app_dir / "data.json"

    def _md_path(self):
        return self.app_dir / "memory.md"

    def _bak_path(self):
        return self.app_dir / "data.mindtidy.bak.json"

    def _load_data(self):
        try:
            return json.loads(self._data_path().read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}

    def _history_text(self, limit=30):
        try:
            from chat.chat_store import ChatStore
            page = ChatStore(self.app_dir / "chat.db").page(limit=limit)
            rows = page.get("rows") or []
            lines = []
            for r in rows:
                role = "主人" if r.get("role") == "user" else "糯米"
                t = str(r.get("text") or "").strip()
                if t:
                    lines.append(role + "：" + t[:120])
            return "\n".join(lines)
        except Exception:  # noqa: BLE001
            return ""

    def build_prompt(self):
        data = self._load_data()
        mem = data.get("mem") if isinstance(data.get("mem"), dict) else {}
        core = mem.get("core") if isinstance(mem.get("core"), dict) else {}
        items = [str(x.get("text") or "") for x in (mem.get("items") or []) if isinstance(x, dict)]
        persona = data.get("persona") if isinstance(data.get("persona"), dict) else {}
        shown_persona = {k: persona.get(k) for k in ("tone", "cling", "extra") if persona.get(k) not in (None, "")}
        return "\n".join([
            "现有画像概述：" + (str(core.get("summary") or "") or "（空）"),
            "现有记忆条目：" + ("；".join(t for t in items if t) or "（空）"),
            "现有表达层：" + json.dumps(shown_persona, ensure_ascii=False),
            "最近聊天：\n" + (self._history_text(30) or "（无）"),
            "请输出记忆整理 JSON 补丁。",
        ])

    def _gen_llm(self):
        if not self.send_hub:
            return {}
        try:
            base, model, key = self.send_hub._cfg()
            if not key:
                return {}
            data = self.send_hub._post(
                base + "/chat/completions", key,
                {"model": model,
                 "messages": [{"role": "system", "content": MIND_TIDY_PROMPT},
                              {"role": "user", "content": self.build_prompt()}],
                 "stream": False},
                timeout=90,
            )
            return _extract_json(data["choices"][0]["message"]["content"])
        except Exception:  # noqa: BLE001
            return {}

    def run(self):
        with self._lock:
            data = self._load_data()
            try:
                patch = self._generator()
            except Exception:  # noqa: BLE001
                patch = {}
            if not isinstance(patch, dict):
                patch = {}
            now_iso = self._now().isoformat(timespec="seconds")
            new_data, changes, md = apply_patch(data, patch, now_iso)
            try:
                self._bak_path().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                self._data_path().write_text(json.dumps(new_data, ensure_ascii=False, indent=2), encoding="utf-8")
                self._md_path().write_text(md, encoding="utf-8")
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "err": str(exc)[:120]}
            summary = "记忆整理：新增%d 修改%d 删除%d 画像%d 表达%d 跳过%d" % (
                changes["add"], changes["update"], changes["delete"],
                changes["core"], changes["persona"], changes["skipped"])
            self.last = {"at": now_iso, "changes": changes, "summary": summary}
            return {"ok": True, "changes": changes, "summary": summary}

    def undo(self):
        with self._lock:
            if not self._bak_path().exists():
                return {"ok": False, "err": "没有可撤销的整理"}
            try:
                self._data_path().write_text(self._bak_path().read_text(encoding="utf-8"), encoding="utf-8")
                self._bak_path().unlink()
                return {"ok": True, "summary": "已撤销上一次记忆整理"}
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "err": str(exc)[:120]}

    def status(self):
        return {"last": self.last}

    def _seconds_to_next(self):
        now = self._now()
        nxt = now.replace(hour=3, minute=30, second=0, microsecond=0)
        if nxt <= now:
            nxt = nxt + datetime.timedelta(days=1)
        return max(30.0, (nxt - now).total_seconds())

    def _loop(self):
        while not self._stop.is_set():
            sec = self._seconds_to_next()
            if self._stop.wait(min(sec, 3600)):
                return
            if sec <= 3600:
                try:
                    self.run()
                except Exception:  # noqa: BLE001
                    pass

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="mindtidy", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
