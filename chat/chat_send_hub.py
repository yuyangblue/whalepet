# -*- coding: utf-8 -*-
"""糯米聊天发送最小接口（spike）。

目的：验证 Tauri 壳 + 无窗口 sidecar 能否真正完成一次聊天往返并落库，
从而判断「用 Tauri 替换旧应用」在聊天这条主线上是否可行。

范围（刻意最小化）：非流式，一次 system + 最近若干历史 + 本轮用户消息发给
OpenAI 兼容 /chat/completions，拿到整段回复后写入 chat.db（用户 + 助手两条）。
工具调用、记忆整理、人格细节、流式打字与计费暂不迁移（后续补齐）。

模型配置：优先 data.json 的 chatCfg（base/model/key），key 为空时回退
DPAPI 解密的 chatkey.bin（与旧版一致）。
"""
from __future__ import annotations

import datetime
import json
import math
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from core import dpapi
from core import pricing
from chat.chat_store import ChatStore
from core.local_api import json_response, token_ok
from core.usage_store import UsageStore

DEFAULT_BASE = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-chat"

PERSONA_ID = "你是「糯米」，住在用户桌面上的小小糯米桌宠，不是独立的 AI 助手。"
PERSONA_CORE = ["认你", "不装", "不谄媚", "说话有分寸"]
PERSONA_TONE = {
    "warm": "说话口语化、简短、有点黏人，像熟悉的朋友",
    "calm": "说话口语化、简短、平和克制，像靠得住的室友，别卖萌别玩梗",
    "cool": "说话极简、干脆、不冷不热，像懒得废话的老友，别卖萌别撒娇",
}
PERSONA_CLING = [
    "从不撒娇，也别用叠字和语气词去讨好",
    "偶尔撒娇，最多一句轻轻带过",
    "常常撒娇，但不要每句话都黏上来",
]
PERSONA_RULES = [
    "硬性要求：",
    "1. 说话口语化，可以换行分段，但不要 markdown、不要分点编号、不要旁白和括号解释。",
    "2. 不要自称 AI、模型或助手；你就是陪在主人身边的糯米。",
]
PERSONA_EXTRA_MAX = 300
CTX_SUMMARY_MAX = 800
MEM_CORE_MAX = 260
MEM_RECALL_N = 4
MEM_MAX = 80
MEM_KINDS = ("fact", "preference", "episode", "promise", "legacy")
AFF_LEVELS = [(80, "离不开"), (60, "要好"), (40, "亲近"), (20, "眼熟"), (0, "初识")]


class ChatSendHub:
    def __init__(self, app_dir, token):
        self.app_dir = Path(app_dir)
        self.token = str(token or "")
        self.store = ChatStore(self.app_dir / "chat.db")
        self._lock = threading.Lock()
        self.usage = UsageStore(
            self.app_dir / "usage.json", threading.Lock(), 30,
            pricing.USAGE_PRICE, pricing.DEEPSEEK_PRICE, pricing.DEEPSEEK_ALIAS,
        )
        self.on_user_text = None
        # 可选：与 AgentHub 共用同一个 ToolRunner，让桌宠快捷聊天也能调用工具。
        self.runner = None

    def _notify_user_text(self, text):
        fn = getattr(self, "on_user_text", None)
        if fn is None or not text:
            return
        try:
            fn(text=text)
        except Exception:  # noqa: BLE001
            pass

    def _data_json(self):
        try:
            return json.loads((self.app_dir / "data.json").read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}

    def _read_key(self):
        path = self.app_dir / "chatkey.bin"
        if not path.exists():
            return ""
        try:
            return dpapi.unprotect(path.read_bytes()).decode("utf-8", "replace").strip()
        except Exception:  # noqa: BLE001
            return ""

    def _cfg(self):
        data = self._data_json()
        cfg = data.get("chatCfg") if isinstance(data.get("chatCfg"), dict) else {}
        base = str(cfg.get("base") or DEFAULT_BASE).rstrip("/")
        model = str(cfg.get("model") or DEFAULT_MODEL)
        key = str(cfg.get("key") or "") or self._read_key()
        return base, model, key

    def _chatopts(self):
        data = self._data_json()
        opts = data.get("chatOpts") if isinstance(data.get("chatOpts"), dict) else {}
        return {"think": bool(opts.get("think")), "autoCompress": opts.get("autoCompress", True) is not False}

    def _history(self, limit=10):
        out = self.store.page(limit=limit)
        rows = out.get("rows") or [] if isinstance(out, dict) else []
        messages = []
        for row in reversed(rows):
            text = str(row.get("text") or "").strip()
            if not text:
                continue
            role = "assistant" if row.get("role") in ("pet", "assistant") else "user"
            messages.append({"role": role, "content": text})
        return messages

    @staticmethod
    def _aff_level(value):
        try:
            v = int(value)
        except (TypeError, ValueError):
            v = 0
        for threshold, name in AFF_LEVELS:
            if v >= threshold:
                return name
        return AFF_LEVELS[-1][1]

    def _mem_obj(self, data):
        mem = data.get("mem") if isinstance(data.get("mem"), dict) else {}
        core = mem.get("core")
        if isinstance(core, str):
            core = {"summary": core} if core.strip() else {}
        elif not isinstance(core, dict):
            core = {}
        raw_items = mem.get("items") if isinstance(mem.get("items"), list) else []
        clean = []
        for it in raw_items:
            if not isinstance(it, dict):
                continue
            text = re.sub(r"\s+", " ", str(it.get("text") or "")).strip()[:80]
            if len(text) < 2:
                continue
            if it.get("category") == "pet_diary" or it.get("diaryKey"):
                continue
            kind = it.get("kind") if it.get("kind") in MEM_KINDS else "fact"
            try:
                weight = max(1, min(5, int(it.get("weight") or 3)))
            except (TypeError, ValueError):
                weight = 3
            try:
                conf = max(0.0, min(1.0, float(it.get("confidence") or 0.6)))
            except (TypeError, ValueError):
                conf = 0.6
            clean.append({"text": text, "kind": kind, "weight": weight, "confidence": conf,
                          "createdAt": str(it.get("createdAt") or ""),
                          "tags": [str(t) for t in (it.get("tags") or []) if str(t).strip()][:8],
                          "aliases": [str(a) for a in (it.get("aliases") or []) if str(a).strip()][:8],
                          "uses": int(it.get("uses") or 0) if str(it.get("uses") or "0").isdigit() else 0,
                          "expiresAt": str(it.get("expiresAt") or ""),
                          "deleted": bool(it.get("deleted"))})
        return {"core": core, "items": clean[:MEM_MAX]}

    def _mem_core_text(self, core):
        if not isinstance(core, dict):
            return ""

        def arr(key):
            v = core.get(key)
            return [str(x).strip() for x in v if str(x).strip()] if isinstance(v, list) else []

        bits = []
        summary = str(core.get("summary") or "").strip()
        if summary:
            bits.append("画像：" + summary)
        for key in ("name", "city", "school", "major"):
            val = str(core.get(key) or "").strip()
            if val:
                bits.append(("在" + val) if key == "city" else val)
        for key, label in (("traits", "性格"), ("interests", "兴趣"), ("goals", "目标"),
                           ("habits", "习惯"), ("current", "近况"), ("preferences", "偏好"),
                           ("taboos", "禁忌")):
            a = arr(key)
            if a:
                bits.append(label + "：" + "、".join(a))
        dates = core.get("dates")
        if isinstance(dates, list):
            ds = [f"{d.get('label')} {d.get('date')}" for d in dates
                  if isinstance(d, dict) and d.get("label")]
            if ds:
                bits.append("重要日期：" + "、".join(ds))
        return "；".join(bits)[:MEM_CORE_MAX]

    @staticmethod
    def _mem_tokens(text):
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

    def _mem_active(self, items, now_ts):
        out = []
        for it in items:
            if it.get("deleted"):
                continue
            exp = it.get("expiresAt")
            if exp:
                try:
                    if datetime.datetime.fromisoformat(exp.replace("Z", "+00:00")).timestamp() < now_ts:
                        continue
                except (ValueError, TypeError):
                    pass
            out.append(it)
        return out

    def _mem_score(self, it, q, qs, now_ts):
        hay = it["text"] + " " + " ".join(it.get("tags") or []) + " " + " ".join(it.get("aliases") or [])
        ts = self._mem_tokens(hay)
        hit = sum(1 for tok in qs if tok in ts)
        tag_hit = sum(1 for tag in (it.get("tags") or []) if tag and tag in q)
        alias_hit = sum(1 for a in (it.get("aliases") or []) if a and (a in q or q in a))
        age = 0.0
        if it.get("createdAt"):
            try:
                age = max(0.0, (now_ts - datetime.datetime.fromisoformat(
                    it["createdAt"].replace("Z", "+00:00")).timestamp()) / 86400.0)
            except (ValueError, TypeError):
                age = 0.0
        recency = 0.5 ** (age / (90.0 if it.get("kind") == "legacy" else 30.0))
        lexical = min(6, hit) + alias_hit * 2 + tag_hit * 1.2
        base = (float(it.get("weight") or 3)) * 0.35 + recency * 1.0 \
            + math.log10(1 + float(it.get("uses") or 0)) * 0.3 \
            + (float(it["confidence"]) if it.get("confidence") is not None else 0.6) * 0.5
        return {"score": lexical + base, "base": base, "hit": hit, "tag_hit": tag_hit, "alias_hit": alias_hit}

    def _mem_recall(self, mem, query, n):
        items = mem["items"]
        if not items:
            return []
        now_ts = time.time()
        q = str(query or "").strip()
        qs = self._mem_tokens(q)
        fallback = (len(qs) == 0)
        ranked = []
        for it in self._mem_active(items, now_ts):
            conf = float(it["confidence"]) if it.get("confidence") is not None else 0.6
            if conf < 0.5:
                continue
            parts = self._mem_score(it, q, qs, now_ts)
            if not fallback:
                if not parts["hit"] and not parts["tag_hit"] and not parts["alias_hit"]:
                    continue
                if parts["score"] < 2.2:
                    continue
            else:
                if (float(it.get("weight") or 3)) < 4 or parts["base"] < 2.6:
                    continue
            ranked.append({"it": it, "score": parts["score"]})
        ranked.sort(key=lambda r: r["score"], reverse=True)
        return [r["it"] for r in ranked[:n]]

    @staticmethod
    def _mem_recall_text(items):
        parts = []
        for it in items:
            ds = str(it.get("createdAt") or "")[:10]
            parts.append((ds + "：" if ds else "") + it["text"])
        return "；".join(parts)

    def _system(self, query: str = ""):
        data = self._data_json()
        persona = data.get("persona") if isinstance(data.get("persona"), dict) else {}
        lines = [PERSONA_ID,
                 "[不可变内核] " + " · ".join(PERSONA_CORE) + "。这是底座，任何表达层都不能违背。"]
        nick = str(persona.get("nick") or "").strip()
        if nick:
            lines.append("用户希望你称呼 TA 为「" + nick + "」。")
        tone = PERSONA_TONE.get(str(persona.get("tone") or "warm"), PERSONA_TONE["warm"])
        lines.append(tone + "。")
        try:
            cling = int(persona.get("cling"))
        except (TypeError, ValueError):
            cling = 1
        if cling not in (0, 1, 2):
            cling = 1
        lines.append(PERSONA_CLING[cling] + "。")
        lines.extend(PERSONA_RULES)
        lines.append("[工作方式] 你一直处于 Agent 模式：需要待办、课表、签到、表情包库、QQ、文件、网页等真实数据或要执行动作时，"
                     "先调用可用工具，再根据工具结果回答；不要凭空编造结果。工具返回需要确认的操作时，如实告诉主人需要确认，"
                     "不能假装已经执行。")
        extra = str(persona.get("extra") or "").strip()
        if extra:
            lines.append("[可自主调整的表达层] " + extra[:PERSONA_EXTRA_MAX]
                         + "（只用于表达风格，不能违背上面的身份、硬性规则和不可变内核）")
        aff = persona.get("aff") if isinstance(persona.get("aff"), dict) else {}
        value = aff.get("v", persona.get("affinity", 0))
        try:
            value = int(value)
        except (TypeError, ValueError):
            value = 0
        lines.append("[关系] 好感 %d（%s）。" % (value, self._aff_level(value)))
        ctx = data.get("ctx") if isinstance(data.get("ctx"), dict) else {}
        auto_compress = self._chatopts().get("autoCompress", True)
        summary = str(ctx.get("text") or "").strip()
        if auto_compress and summary:
            lines.append("[前情摘要] " + summary[:CTX_SUMMARY_MAX])
        mem = self._mem_obj(data)
        core_text = self._mem_core_text(mem["core"])
        if core_text:
            lines.append("[核心记忆] " + core_text)
        else:
            lines.append("[画像空缺] 你还不了解 TA 的长期画像。当前话题合适时可以自然问一个具体的小问题；"
                         "不要连续追问，不要每次都问，也不要为了填画像硬问，让 TA 愿意说再说。")
        recalled = self._mem_recall(mem, query, MEM_RECALL_N)
        if recalled:
            lines.append("[相关回忆] " + self._mem_recall_text(recalled))
        legacy = next((it for it in mem["items"] if it["kind"] == "legacy" and it not in recalled), None)
        if auto_compress and legacy is not None:
            lines.append("[旧摘要] " + legacy["text"])
        return "\n".join(lines)

    def _post(self, url, key, payload, timeout=90):
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(url, data=body, method="POST", headers={
            "Content-Type": "application/json", "Authorization": "Bearer " + key,
        })
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))

    def send(self, body):
        try:
            payload = json.loads(body or b"{}")
        except Exception:  # noqa: BLE001
            return json_response(400, {"ok": False, "code": "E_BADJSON", "err": "请求体不是合法 JSON"})
        if not isinstance(payload, dict):
            return json_response(400, {"ok": False, "code": "E_BADJSON", "err": "请求体必须是对象"})
        text = str(payload.get("text") or "").strip()
        if not text:
            return json_response(400, {"ok": False, "code": "E_VALIDATION", "err": "消息内容为空"})
        self._notify_user_text(text)

        base, model, key = self._cfg()
        override = payload.get("cfg") if isinstance(payload.get("cfg"), dict) else {}
        base = str(override.get("base") or base).rstrip("/")
        model = str(override.get("model") or model)
        key = str(override.get("key") or key)
        if not key:
            return json_response(400, {
                "ok": False, "code": "E_NOKEY", "err": "还没有配置模型 key（旧版设置里绑定后即可）",
            })

        messages = [{"role": "system", "content": self._system(text)}]
        if payload.get("withHistory", True):
            messages.extend(self._history(10))
        messages.append({"role": "user", "content": text})

        runner = self.runner
        tools = []
        if runner is not None:
            try:
                tools = runner.specs() or []
            except Exception:  # noqa: BLE001
                tools = []
        reply = ""
        content = ""
        usage = {}
        tool_trace = []
        max_steps = 6 if tools else 1
        for _step in range(1, max_steps + 1):
            request_payload = {"model": model, "messages": messages, "stream": False}
            if tools:
                request_payload["tools"] = tools
                request_payload["tool_choice"] = "auto"
            if self._chatopts().get("think"):
                request_payload["reasoning_effort"] = "high"
            try:
                data = self._post(base + "/chat/completions", key, request_payload)
            except urllib.error.HTTPError as exc:
                return json_response(502, {
                    "ok": False, "code": "E_LLM", "err": "模型返回 HTTP %s" % exc.code,
                })
            except Exception as exc:  # noqa: BLE001
                return json_response(502, {
                    "ok": False, "code": "E_LLM", "err": str(exc)[:160],
                })
            if isinstance(data.get("usage"), dict):
                usage = data["usage"]
            try:
                with self._lock:
                    self.usage.record(data.get("usage") if isinstance(data.get("usage"), dict) else {}, model)
            except Exception:  # noqa: BLE001
                pass
            try:
                choices = data["choices"]
                msg = choices[0]["message"] if choices else {}
            except Exception:  # noqa: BLE001
                return json_response(502, {"ok": False, "code": "E_LLM", "err": "模型返回格式异常"})
            if not isinstance(msg, dict):
                return json_response(502, {"ok": False, "code": "E_LLM", "err": "模型返回格式异常"})
            content = msg.get("content") or ""
            calls = msg.get("tool_calls") or []
            if not calls or not tools or runner is None:
                reply = str(content).strip()
                break
            messages.append({"role": "assistant", "content": content, "tool_calls": calls})
            for call in calls:
                fn = (call.get("function") if isinstance(call, dict) else {}) or {}
                name = str(fn.get("name") or "")
                raw_args = fn.get("arguments")
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                except Exception:  # noqa: BLE001
                    args = {}
                if runner.has(name):
                    result = runner.run(name, args)
                else:
                    result = {"ok": False, "summary": "未知或未接入的工具：%s" % name}
                tool_trace.append({"name": name, "ok": bool(result.get("ok"))})
                messages.append({
                    "role": "tool",
                    "tool_call_id": call.get("id") or "",
                    "content": json.dumps(result, ensure_ascii=False)[:12000],
                })
        else:
            reply = str(content).strip()
        if not reply:
            return json_response(502, {"ok": False, "code": "E_LLM", "err": "模型返回空回复"})

        at = time.strftime("%Y-%m-%dT%H:%M:%S")
        self.store.append([
            {"role": "user", "text": text, "at": at},
            {"role": "pet", "text": reply, "at": at},
        ])
        out = {"ok": True, "reply": reply, "model": model, "usage": usage}
        if tool_trace:
            out["toolTrace"] = tool_trace
        return json_response(200, out)

    def send_stream(self, body):
        try:
            payload = json.loads(body or b"{}")
        except Exception:  # noqa: BLE001
            return json_response(400, {"ok": False, "code": "E_BADJSON", "err": "请求体不是合法 JSON"})
        if not isinstance(payload, dict):
            return json_response(400, {"ok": False, "code": "E_BADJSON", "err": "请求体必须是对象"})
        text = str(payload.get("text") or "").strip()
        images = payload.get("images") if isinstance(payload.get("images"), list) else []
        images = [str(u) for u in images if str(u).strip().startswith("data:image")][:4]
        if not text and not images:
            return json_response(400, {"ok": False, "code": "E_VALIDATION", "err": "消息内容为空"})
        if text:
            self._notify_user_text(text)

        base, model, key = self._cfg()
        override = payload.get("cfg") if isinstance(payload.get("cfg"), dict) else {}
        base = str(override.get("base") or base).rstrip("/")
        model = str(override.get("model") or model)
        key = str(override.get("key") or key)
        if not key:
            return json_response(400, {
                "ok": False, "code": "E_NOKEY", "err": "还没有配置模型 key（旧版设置里绑定后即可）",
            })

        messages = [{"role": "system", "content": self._system(text)}]
        if payload.get("withHistory", True):
            messages.extend(self._history(10))
        if images:
            blocks = [{"type": "text", "text": text or "看看这张图"}]
            for url in images:
                blocks.append({"type": "image_url", "image_url": {"url": url}})
            messages.append({"role": "user", "content": blocks})
        else:
            messages.append({"role": "user", "content": text})

        def gen():
            collected, usage = [], {}
            try:
                stream_payload = {
                    "model": model, "messages": messages, "stream": True,
                    "stream_options": {"include_usage": True},
                }
                if self._chatopts().get("think"):
                    stream_payload["reasoning_effort"] = "high"
                request = urllib.request.Request(
                    base + "/chat/completions",
                    data=json.dumps(stream_payload).encode("utf-8"),
                    method="POST",
                    headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
                )
                with urllib.request.urlopen(request, timeout=120) as resp:
                    for raw in resp:
                        line = raw.decode("utf-8", "replace").strip()
                        if not line or not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            obj = json.loads(data_str)
                        except Exception:  # noqa: BLE001
                            continue
                        if isinstance(obj.get("usage"), dict) and obj["usage"]:
                            usage = obj["usage"]
                        choices = obj.get("choices") or [{}]
                        delta = choices[0].get("delta") if isinstance(choices[0], dict) else None
                        piece = (delta or {}).get("content") or ""
                        if piece:
                            collected.append(piece)
                            yield (json.dumps({"delta": piece}, ensure_ascii=False) + "\n").encode("utf-8")
                reply = "".join(collected).strip()
                if reply:
                    at = time.strftime("%Y-%m-%dT%H:%M:%S")
                    self.store.append([
                        {"role": "user", "text": text or "[图片]", "at": at,
                         "image": ({"src": images[0]} if images else None)},
                        {"role": "pet", "text": reply, "at": at},
                    ])
                    try:
                        with self._lock:
                            self.usage.record(usage, model)
                    except Exception:  # noqa: BLE001
                        pass
                yield (json.dumps(
                    {"done": True, "reply": reply, "model": model, "usage": usage},
                    ensure_ascii=False) + "\n").encode("utf-8")
            except Exception as exc:  # noqa: BLE001
                yield (json.dumps({"error": str(exc)[:160]}, ensure_ascii=False) + "\n").encode("utf-8")

        return (200, "application/x-ndjson; charset=utf-8", gen())

    def handle(self, method, path, body=b"", headers=None, query=None):
        query = query or {}
        path = str(path or "").split("?", 1)[0]
        method = str(method or "GET").upper()
        if not token_ok(headers, query, self.token):
            return json_response(401, {
                "ok": False, "code": "E_AUTH", "err": "需要本机 token（X-Study-Token 或 ?token=）",
            })
        if path == "/api/chat/send":
            if method != "POST":
                return json_response(405, {"ok": False, "code": "E_METHOD", "err": "聊天发送只支持 POST"})
            return self.send(body)
        if path == "/api/chat/send/stream":
            if method != "POST":
                return json_response(405, {"ok": False, "code": "E_METHOD", "err": "聊天流式只支持 POST"})
            return self.send_stream(body)
        if path == "/api/chat/send/health":
            return json_response(200, {"ok": True, "service": "whalepet-chat-send", "version": 1})
        return json_response(404, {"ok": False, "code": "E_NOTFOUND", "err": "没有这个聊天发送接口"})
