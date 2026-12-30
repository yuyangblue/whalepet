# -*- coding: utf-8 -*-
"""糯米 sidecar 的 Agent 工具循环（M1，非流式）。

复用 ChatSendHub 的模型配置、人格 system、历史、计费、落库；新增多步工具循环：
调 /chat/completions（带 tools）→ 解析 tool_calls → 用 ToolRunner 执行只读工具 →
把结果作为 role=tool 回填 → 直到模型不再调用工具产出最终回复。最多 6 步。

只接入只读工具；写工具/审批/UI/插件留 M3/M4。流式先不做（M1 用非流式验证工具可行性）。
"""
from __future__ import annotations

import json
import random
import threading
import time
from pathlib import Path

from core.approval_policy import load_policy
from core.local_api import json_response, token_ok

MAX_STEPS = 6
TOOL_CONTENT_LIMIT = 12000


class AgentHub:
    def __init__(self, app_dir, token, tool_runner, send_hub, event_bus=None):
        self.app_dir = app_dir
        self.token = str(token or "")
        self.runner = tool_runner
        self.send = send_hub
        self.event_bus = event_bus
        self.bg_agent = None
        self.mindtidy = None
        self.on_user_text = None
        self._alock = threading.Lock()
        self._actions_file = Path(app_dir) / "pending_actions.json"

    # ---------- 审批动作队列（P0-3：草案 + 审批中心 + 执行） ----------
    def _actions_load(self):
        try:
            data = json.loads(self._actions_file.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:  # noqa: BLE001
            return {}

    def _actions_save(self, data):
        try:
            tmp = self._actions_file.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self._actions_file)
        except Exception:  # noqa: BLE001
            pass

    def _approval_all(self):
        try:
            policy = load_policy(Path(self.app_dir) / "approvals.json")
            return (policy.get("mode") or "safe") == "all"
        except Exception:  # noqa: BLE001
            return False

    def _exec_action(self, kind, args):
        if self.runner is None:
            return {"ok": False, "summary": "插件运行时未就绪"}
        exec_fn = getattr(self.runner, "exec_action", None) or self.runner.exec_plugin
        try:
            return exec_fn(kind, args if isinstance(args, dict) else {}) or {}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "summary": str(exc)[:160]}

    def _action_propose(self, payload):
        kind = str(payload.get("kind") or payload.get("tool") or "").strip()
        if not kind:
            return json_response(400, {"ok": False, "code": "E_VALIDATION", "err": "缺少 kind"})
        args = payload.get("args") if isinstance(payload.get("args"), dict) else {}
        desc = str(payload.get("desc") or kind).strip()
        aid = "act_" + time.strftime("%y%m%d%H%M%S") + "%03d" % random.randint(0, 999)
        rec = {"id": aid, "kind": kind, "args": args, "desc": desc,
               "status": "pending", "created": int(time.time() * 1000)}
        auto = self._approval_all()
        with self._alock:
            data = self._actions_load()
            data[aid] = rec
            if auto:
                res = self._exec_action(kind, args)
                rec["status"] = "applied" if res.get("ok") else "failed"
                rec["summary"] = res.get("summary") or ""
                rec["result"] = res.get("data")
                data[aid] = rec
            self._actions_save(data)
        if auto:
            return json_response(200, {"ok": rec["status"] == "applied", "id": aid,
                                       "status": rec["status"], "autoApproved": True,
                                       "summary": rec.get("summary") or ""})
        return json_response(200, {"ok": True, "id": aid, "status": "pending",
                                   "desc": desc, "summary": desc + "，等主人点头"})

    def _action_apply_id(self, aid):
        aid = str(aid or "").strip()
        with self._alock:
            data = self._actions_load()
            rec = data.get(aid)
            if not isinstance(rec, dict):
                return json_response(404, {"ok": False, "code": "E_EXPIRED", "err": "这条已经过期了", "id": aid})
            if rec.get("status") != "pending":
                return json_response(200, {"ok": rec.get("status") == "applied", "id": aid,
                                           "status": rec.get("status"), "summary": rec.get("summary") or ""})
            res = self._exec_action(rec.get("kind"), rec.get("args") or {})
            rec["status"] = "applied" if res.get("ok") else "failed"
            rec["summary"] = res.get("summary") or ""
            rec["result"] = res.get("data")
            data[aid] = rec
            self._actions_save(data)
        return json_response(200, {"ok": bool(res.get("ok")), "id": aid, "status": rec["status"],
                                   "summary": rec.get("summary") or "", "data": rec.get("result")})

    def _action_cancel(self, aid):
        aid = str(aid or "").strip()
        with self._alock:
            data = self._actions_load()
            rec = data.get(aid)
            if not isinstance(rec, dict):
                return json_response(404, {"ok": False, "code": "E_EXPIRED", "err": "这条已经过期了", "id": aid})
            if rec.get("status") == "pending":
                rec["status"] = "cancelled"
                data[aid] = rec
                self._actions_save(data)
        return json_response(200, {"ok": True, "id": aid, "status": rec.get("status")})

    def _action_status(self, aid):
        rec = self._actions_load().get(str(aid or "").strip())
        if not isinstance(rec, dict):
            return json_response(404, {"ok": False, "code": "E_EXPIRED", "err": "没有这条动作"})
        return json_response(200, {"ok": True, **rec})

    def _action_pending(self):
        data = self._actions_load()
        rows = [{"id": r.get("id"), "kind": r.get("kind"), "desc": r.get("desc"),
                 "status": r.get("status"), "created": r.get("created")}
                for r in data.values() if isinstance(r, dict) and r.get("status") == "pending"]
        rows.sort(key=lambda x: x.get("created") or 0, reverse=True)
        return json_response(200, {"ok": True, "items": rows})

    def _vision(self, body):
        try:
            payload = json.loads(body or b"{}")
        except Exception:  # noqa: BLE001
            return json_response(400, {"ok": False, "code": "E_BADJSON", "err": "请求体不是合法 JSON"})
        if not isinstance(payload, dict):
            payload = {}
        _text, images, messages = self._build_messages(payload)
        if not images:
            return json_response(400, {"ok": False, "code": "E_VALIDATION", "err": "缺少图片"})
        base, model, key = self.send._cfg()
        if not key:
            return json_response(400, {"ok": False, "code": "E_NOKEY", "err": "还没有配置模型 key"})
        try:
            data = self.send._post(base + "/chat/completions", key, {
                "model": model, "messages": messages, "stream": False,
            })
        except Exception as exc:  # noqa: BLE001
            return json_response(502, {"ok": False, "code": "E_LLM", "err": str(exc)[:160]})
        choices = data.get("choices") or [{}]
        msg = choices[0].get("message") if isinstance(choices[0], dict) else {}
        content = (msg or {}).get("content") or ""
        return json_response(200, {"ok": True, "text": content, "model": model})

    def _build_messages(self, payload):
        text = str(payload.get("text") or "").strip()
        images = payload.get("images") if isinstance(payload.get("images"), list) else []
        images = [str(u) for u in images if str(u).strip().startswith("data:image")][:4]
        messages = [{"role": "system", "content": self.send._system()}]
        if payload.get("withHistory", True):
            messages.extend(self.send._history(10))
        if images:
            blocks = [{"type": "text", "text": text or "看看这张图"}]
            for url in images:
                blocks.append({"type": "image_url", "image_url": {"url": url}})
            messages.append({"role": "user", "content": blocks})
        else:
            messages.append({"role": "user", "content": text})
        return text, images, messages

    def run(self, body):
        try:
            payload = json.loads(body or b"{}")
        except Exception:  # noqa: BLE001
            return json_response(400, {"ok": False, "code": "E_BADJSON", "err": "请求体不是合法 JSON"})
        if not isinstance(payload, dict):
            return json_response(400, {"ok": False, "code": "E_BADJSON", "err": "请求体必须是对象"})
        text, images, messages = self._build_messages(payload)
        if not text and not images:
            return json_response(400, {"ok": False, "code": "E_VALIDATION", "err": "消息内容为空"})
        if text and self.on_user_text:
            try:
                self.on_user_text(text=text)
            except Exception:  # noqa: BLE001
                pass

        base, model, key = self.send._cfg()
        override = payload.get("cfg") if isinstance(payload.get("cfg"), dict) else {}
        base = str(override.get("base") or base).rstrip("/")
        model = str(override.get("model") or model)
        key = str(override.get("key") or key)
        if not key:
            return json_response(400, {"ok": False, "code": "E_NOKEY", "err": "还没有配置模型 key"})

        tools = self.runner.specs() if self.runner else []
        trace = []
        usage = {}
        reply = ""
        step = 0
        for step in range(1, MAX_STEPS + 1):
            try:
                data = self.send._post(base + "/chat/completions", key, {
                    "model": model, "messages": messages,
                    "tools": tools, "tool_choice": "auto", "stream": False,
                })
            except Exception as exc:  # noqa: BLE001
                return json_response(502, {"ok": False, "code": "E_LLM", "err": str(exc)[:160]})
            usage = data.get("usage") if isinstance(data.get("usage"), dict) else usage
            try:
                with self.send._lock:
                    self.send.usage.record(usage, model)
            except Exception:  # noqa: BLE001
                pass
            choices = data.get("choices") or [{}]
            msg = choices[0].get("message") if isinstance(choices[0], dict) else {}
            msg = msg or {}
            content = msg.get("content") or ""
            calls = msg.get("tool_calls") or []
            if not calls:
                reply = str(content).strip()
                break
            messages.append({"role": "assistant", "content": content, "tool_calls": calls})
            for call in calls:
                fn = call.get("function") if isinstance(call, dict) else {}
                fn = fn or {}
                name = str(fn.get("name") or "")
                raw_args = fn.get("arguments")
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                except Exception:  # noqa: BLE001
                    args = {}
                if self.runner and self.runner.has(name):
                    result = self.runner.run(name, args)
                else:
                    result = {"ok": False, "summary": "未知或未接入的工具：%s" % name}
                trace.append({"name": name, "ok": bool(result.get("ok"))})
                messages.append({
                    "role": "tool",
                    "tool_call_id": call.get("id") or "",
                    "content": json.dumps(result, ensure_ascii=False)[:TOOL_CONTENT_LIMIT],
                })
        else:
            reply = str(content).strip() or "（这一步想得有点久，先说到这）"

        if reply:
            at = time.strftime("%Y-%m-%dT%H:%M:%S")
            try:
                self.send.store.append([
                    {"role": "user", "text": text or "[图片]", "at": at,
                     "image": ({"src": images[0]} if images else None)},
                    {"role": "pet", "text": reply, "at": at},
                ])
            except Exception:  # noqa: BLE001
                pass
        return json_response(200, {
            "ok": True, "reply": reply, "model": model, "usage": usage,
            "steps": step, "toolTrace": trace,
        })

    def run_stream(self, body):
        try:
            payload = json.loads(body or b"{}")
        except Exception:  # noqa: BLE001
            return json_response(400, {"ok": False, "code": "E_BADJSON", "err": "请求体不是合法 JSON"})
        if not isinstance(payload, dict):
            return json_response(400, {"ok": False, "code": "E_BADJSON", "err": "请求体必须是对象"})
        text, images, messages = self._build_messages(payload)
        if not text and not images:
            return json_response(400, {"ok": False, "code": "E_VALIDATION", "err": "消息内容为空"})
        if text and self.on_user_text:
            try:
                self.on_user_text(text=text)
            except Exception:  # noqa: BLE001
                pass
        base, model, key = self.send._cfg()
        override = payload.get("cfg") if isinstance(payload.get("cfg"), dict) else {}
        base = str(override.get("base") or base).rstrip("/")
        model = str(override.get("model") or model)
        key = str(override.get("key") or key)
        if not key:
            return json_response(400, {"ok": False, "code": "E_NOKEY", "err": "还没有配置模型 key"})
        tools = self.runner.specs() if self.runner else []

        def gen():
            trace, usage, reply, step, approvals = [], {}, "", 0, []
            content = ""
            for step in range(1, MAX_STEPS + 1):
                try:
                    data = self.send._post(base + "/chat/completions", key, {
                        "model": model, "messages": messages,
                        "tools": tools, "tool_choice": "auto", "stream": False,
                    })
                except Exception as exc:  # noqa: BLE001
                    yield (json.dumps({"error": str(exc)[:160]}, ensure_ascii=False) + "\n").encode("utf-8")
                    return
                usage = data.get("usage") if isinstance(data.get("usage"), dict) else usage
                try:
                    with self.send._lock:
                        self.send.usage.record(usage, model)
                except Exception:  # noqa: BLE001
                    pass
                choices = data.get("choices") or [{}]
                msg = (choices[0].get("message") if isinstance(choices[0], dict) else {}) or {}
                content = msg.get("content") or ""
                calls = msg.get("tool_calls") or []
                if not calls:
                    reply = str(content).strip()
                    break
                messages.append({"role": "assistant", "content": content, "tool_calls": calls})
                for call in calls:
                    fn = (call.get("function") if isinstance(call, dict) else {}) or {}
                    name = str(fn.get("name") or "")
                    raw = fn.get("arguments")
                    try:
                        args = json.loads(raw) if isinstance(raw, str) else (raw or {})
                    except Exception:  # noqa: BLE001
                        args = {}
                    yield (json.dumps({"tool": name}, ensure_ascii=False) + "\n").encode("utf-8")
                    if self.runner and self.runner.has(name):
                        result = self.runner.run(name, args)
                    else:
                        result = {"ok": False, "summary": "未知或未接入的工具：%s" % name}
                    if isinstance(result, dict) and result.get("need_approve"):
                        approvals.append({"tool": name, "args": args, "summary": result.get("summary") or ""})
                        yield (json.dumps({"approve": approvals[-1]}, ensure_ascii=False) + "\n").encode("utf-8")
                    trace.append({"name": name, "ok": bool(result.get("ok"))})
                    messages.append({
                        "role": "tool", "tool_call_id": call.get("id") or "",
                        "content": json.dumps(result, ensure_ascii=False)[:TOOL_CONTENT_LIMIT],
                    })
            else:
                reply = str(content).strip() or "（这一步想得有点久，先说到这）"
            if reply:
                at = time.strftime("%Y-%m-%dT%H:%M:%S")
                try:
                    self.send.store.append([
                        {"role": "user", "text": text or "[图片]", "at": at,
                         "image": ({"src": images[0]} if images else None)},
                        {"role": "pet", "text": reply, "at": at},
                    ])
                except Exception:  # noqa: BLE001
                    pass
                yield (json.dumps({"delta": reply}, ensure_ascii=False) + "\n").encode("utf-8")
            yield (json.dumps({
                "done": True, "reply": reply, "model": model,
                "usage": usage, "steps": step, "toolTrace": trace,
                "approvals": approvals,
            }, ensure_ascii=False) + "\n").encode("utf-8")

        return (200, "application/x-ndjson; charset=utf-8", gen())

    def handle(self, method, path, body=b"", headers=None, query=None):
        query = query or {}
        path = str(path or "").split("?", 1)[0]
        method = str(method or "GET").upper()
        if not token_ok(headers, query, self.token):
            return json_response(401, {
                "ok": False, "code": "E_AUTH", "err": "需要本机 token（X-Study-Token 或 ?token=）",
            })
        if path == "/api/agent/chat":
            if method != "POST":
                return json_response(405, {"ok": False, "code": "E_METHOD", "err": "Agent 聊天只支持 POST"})
            return self.run(body)
        if path == "/api/agent/chat/stream":
            if method != "POST":
                return json_response(405, {"ok": False, "code": "E_METHOD", "err": "Agent 流式只支持 POST"})
            return self.run_stream(body)
        if path == "/api/agent/actions/apply":
            if method != "POST":
                return json_response(405, {"ok": False, "code": "E_METHOD", "err": "审批执行只支持 POST"})
            try:
                payload = json.loads(body or b"{}")
            except Exception:  # noqa: BLE001
                return json_response(400, {"ok": False, "code": "E_BADJSON", "err": "请求体不是合法 JSON"})
            if not isinstance(payload, dict):
                return json_response(400, {"ok": False, "code": "E_BADJSON", "err": "请求体必须是对象"})
            tool = str(payload.get("tool") or "").strip()
            tool_args = payload.get("args") if isinstance(payload.get("args"), dict) else {}
            if not tool or self.runner is None:
                return json_response(400, {"ok": False, "code": "E_VALIDATION", "err": "缺少 tool"})
            exec_fn = getattr(self.runner, "exec_action", None) or self.runner.exec_plugin
            res = exec_fn(tool, tool_args)
            return json_response(200, {
                "ok": bool(res.get("ok")), "summary": res.get("summary") or "",
                "data": res.get("data"), "tool": tool,
            })
        if path == "/api/agent/actions/propose":
            if method != "POST":
                return json_response(405, {"ok": False, "code": "E_METHOD", "err": "只支持 POST"})
            try:
                payload = json.loads(body or b"{}")
            except Exception:  # noqa: BLE001
                payload = {}
            if not isinstance(payload, dict):
                payload = {}
            return self._action_propose(payload)
        if path == "/api/agent/actions/pending":
            return self._action_pending()
        if path == "/api/agent/actions/status":
            return self._action_status(query.get("id"))
        if path in ("/api/agent/actions/approve", "/api/agent/actions/cancel", "/api/agent/actions/reject"):
            if method != "POST":
                return json_response(405, {"ok": False, "code": "E_METHOD", "err": "只支持 POST"})
            try:
                payload = json.loads(body or b"{}")
            except Exception:  # noqa: BLE001
                payload = {}
            if not isinstance(payload, dict):
                payload = {}
            aid = payload.get("id") or query.get("id")
            if path == "/api/agent/actions/approve":
                return self._action_apply_id(aid)
            return self._action_cancel(aid)
        if path == "/api/agent/events/poll":
            events = self.event_bus.poll() if self.event_bus else []
            return json_response(200, {"ok": True, "events": events})
        if path == "/api/agent/mindtidy":
            if self.mindtidy is None:
                return json_response(200, {"ok": False, "err": "记忆整理未启用"})
            if method == "POST":
                try:
                    payload = json.loads(body or b"{}")
                except Exception:  # noqa: BLE001
                    payload = {}
                if not isinstance(payload, dict):
                    payload = {}
                if str(payload.get("action") or "run") == "undo":
                    return json_response(200, self.mindtidy.undo())
                return json_response(200, self.mindtidy.run())
            return json_response(200, {"ok": True, "status": self.mindtidy.status()})
        if path == "/api/agent/bg":
            if self.bg_agent is None:
                return json_response(200, {"ok": True, "enabled": False, "status": None})
            if method == "POST":
                try:
                    payload = json.loads(body or b"{}")
                except Exception:  # noqa: BLE001
                    payload = {}
                if not isinstance(payload, dict):
                    payload = {}
                action = str(payload.get("action") or "force")
                if action == "off":
                    self.bg_agent.enabled = False
                    return json_response(200, {"ok": True, "status": self.bg_agent.status()})
                if action == "on":
                    self.bg_agent.enabled = True
                    return json_response(200, {"ok": True, "status": self.bg_agent.status()})
                if action == "user_reply":
                    self.bg_agent.on_user_message(text=str(payload.get("text") or ""))
                    return json_response(200, {"ok": True, "status": self.bg_agent.status()})
                ev = self.bg_agent.force(str(payload.get("kind") or "chat"))
                return json_response(200, {"ok": bool(ev), "event": ev, "status": self.bg_agent.status()})
            return json_response(200, {"ok": True, "status": self.bg_agent.status()})
        if path == "/api/agent/presence":
            pres = "unknown"
            try:
                if self.bg_agent is not None:
                    pres = self.bg_agent.presence()
            except Exception:  # noqa: BLE001
                pres = "unknown"
            return json_response(200, {"ok": True, "presence": pres})
        if path == "/api/agent/vision":
            if method != "POST":
                return json_response(405, {"ok": False, "code": "E_METHOD", "err": "只支持 POST"})
            return self._vision(body)
        if path == "/api/agent/tools/health":
            tools = self.runner.specs() if self.runner else []
            return json_response(200, {"ok": True, "service": "whalepet-agent", "tools": len(tools), "version": 1})
        return json_response(404, {"ok": False, "code": "E_NOTFOUND", "err": "没有这个 Agent 接口"})
