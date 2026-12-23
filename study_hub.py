# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习平台对外接口（v246，阶段 1）

把「学习数据」安全开放给三方：
- 桌宠 Agent（已有，走 DomainService.apply）
- 独立学习平台.exe（阶段 2，同一份 domain.db）
- 外部 AI（GPT / 豆包 / 支持 MCP 的客户端，走本模块的本地 HTTP + MCP + 导入导出）

设计原则：
1. 只监听 127.0.0.1，且所有接口要带本地 token（X-Study-Token 或 ?token=）。
   token 由主窗在设置里查看/重置，不写进导出的计划文件。
2. 所有写入都汇聚到 DomainService.apply(op)：op_id 幂等、域版本防覆盖、
   动作回执。外部 AI、学习平台、桌宠改的是同一份数据，天然互通，无需同步。
3. MCP 用 JSON-RPC 2.0（initialize / tools/list / tools/call），方便
   Cursor、Claude Desktop 等支持 MCP 的客户端直接挂载；GPT/豆包这类
   生成一段「计划 JSON」后，用 /api/study/import 一键导入即可。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime
from pathlib import Path

TOKEN_FILE = "study_token.json"
PLAN_FORMAT = "whalepet-study-plan"
PLAN_VERSION = 1


# ---------- 本地 token ----------
def token_path(app_dir):
    return Path(app_dir) / TOKEN_FILE


def read_token(app_dir):
    p = token_path(app_dir)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        t = str(d.get("token") or "")
        if t:
            return t
    except Exception:
        pass
    return ""


def ensure_token(app_dir):
    t = read_token(app_dir)
    if t:
        return t
    return rotate_token(app_dir)


def rotate_token(app_dir):
    t = secrets.token_hex(16)
    p = token_path(app_dir)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps({"token": t, "at": time.time()}, ensure_ascii=False),
                       encoding="utf-8")
        tmp.replace(p)
    except Exception:
        pass
    return t


# ---------- MCP 工具清单（简单、面向「改计划」） ----------
MCP_TOOLS = [
    {"name": "study_snapshot",
     "description": "读取学习快照：复习计划、待办、打卡、错题、专注、课表、目标的当前状态与今日/逾期统计。",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "study_review_list",
     "description": "只看复习计划列表（科目/章节/复习日期/完成状态/今日到期与逾期数）。",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "study_review_add",
     "description": "新增一条复习计划并排到某一天。subject=科目，chapter=章节/主题，date=复习日期 YYYY-MM-DD，note=备注，priority=0/1/2。",
     "inputSchema": {"type": "object", "properties": {
         "subject": {"type": "string"}, "chapter": {"type": "string"},
         "date": {"type": "string", "description": "YYYY-MM-DD"},
         "note": {"type": "string"}, "priority": {"type": "integer"}},
         "required": ["date"]}},
    {"name": "study_review_update",
     "description": "修改一条复习计划（改日期=拖拽排期）。id 从 study_review_list 拿；可改 subject/chapter/date/note/priority/done。",
     "inputSchema": {"type": "object", "properties": {
         "id": {"type": "string"}, "subject": {"type": "string"}, "chapter": {"type": "string"},
         "date": {"type": "string"}, "note": {"type": "string"},
         "priority": {"type": "integer"}, "done": {"type": "boolean"}},
         "required": ["id"]}},
    {"name": "study_review_done",
     "description": "把一条复习计划标记完成或重新排上。id 从 study_review_list 拿，done=true 完成 / false 取消。",
     "inputSchema": {"type": "object", "properties": {
         "id": {"type": "string"}, "done": {"type": "boolean"}},
         "required": ["id"]}},
    {"name": "study_review_delete",
     "description": "删除一条复习计划。id 从 study_review_list 拿。",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}},
                     "required": ["id"]}},
    {"name": "study_review_plan",
     "description": "AI 帮用户批量排复习计划：一次传多条 {subject, chapter, date, note?, priority?}，自动按科目+章节+日期去重。",
     "inputSchema": {"type": "object", "properties": {
         "items": {"type": "array", "items": {"type": "object", "properties": {
             "subject": {"type": "string"}, "chapter": {"type": "string"},
             "date": {"type": "string"}, "note": {"type": "string"},
             "priority": {"type": "integer"}}}}},
         "required": ["items"]}},
    {"name": "study_todo_add",
     "description": "新增一条学习待办。text=内容，date=YYYY-MM-DD，at=YYYY-MM-DDTHH:MM。",
     "inputSchema": {"type": "object", "properties": {
         "text": {"type": "string"}, "date": {"type": "string"}, "at": {"type": "string"}},
         "required": ["text"]}},
    {"name": "study_todo_done",
     "description": "完成一条待办。id 或 text（关键词）二选一。",
     "inputSchema": {"type": "object", "properties": {
         "id": {"type": "string"}, "text": {"type": "string"}}}},
    {"name": "study_import_plan",
     "description": "导入一份学习平台导出的计划 JSON（plan 字段是导出文件格式），幂等合入复习计划与待办。",
     "inputSchema": {"type": "object", "properties": {"plan": {"type": "object"}},
                     "required": ["plan"]}},
]
MCP_TOOL_NAMES = {t["name"] for t in MCP_TOOLS}


def _stable_op_id(kind, payload):
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return "ext:" + kind + ":" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


class StudyHub:
    """把 DomainService 包装成本机 HTTP / MCP 接口；不碰窗口，线程安全。"""

    def __init__(self, dsvc, app_dir):
        self.dsvc = dsvc
        self.app_dir = app_dir
        self.token = ensure_token(app_dir)

    # ---------- token 校验 ----------
    def refresh_token(self):
        self.token = read_token(self.app_dir) or self.token
        return self.token

    def _authed(self, headers, query):
        got = ""
        for k, v in (headers or {}).items():
            if str(k).lower() in ("x-study-token", "authorization"):
                got = str(v or "").strip()
                if got.lower().startswith("bearer "):
                    got = got[7:].strip()
                break
        if not got and query.get("token"):
            got = str(query["token"]).strip()
        # 以磁盘上的 token 为准：主窗重置后，所有已存在的接口实例立即作废旧 token
        current = read_token(self.app_dir) or self.token
        return bool(got) and hmac.compare_digest(got, current)

    # ---------- 学习平台完整状态（6 大模块） ----------
    def full_state(self):
        """给独立学习平台窗口的一次性快照：在 dsvc.snapshot() 基础上补齐
        错题本、课表、目标、复盘/自述、打卡连续天数等完整数据。

        写操作仍统一走 /api/study/apply -> DomainService.apply，不另开写入口。
        """
        snap = self.dsvc.snapshot()
        _list = self.dsvc._list
        tk = snap.get('now', {}).get('date') or ''

        # 打卡连续天数：每个打卡任务最近连续打了几天
        def streak(days):
            if not isinstance(days, dict):
                return 0
            from datetime import date, timedelta
            try:
                d = date.fromisoformat(tk)
            except Exception:
                return 0
            n = 0
            while days.get(d.isoformat()):
                n += 1
                d -= timedelta(days=1)
            return n

        ck_tasks = []
        for t in _list('checkin_tasks'):
            days = t.get('days') if isinstance(t.get('days'), dict) else {}
            ck_tasks.append({
                'id': t.get('id'), 'name': t.get('name') or '',
                'since': t.get('since') or '', 'days': days,
                'done': bool(days.get(tk)), 'streak': streak(days),
                'total': sum(1 for v in days.values() if v),
            })
        ck_tasks.sort(key=lambda x: (1 if x['done'] else 0, -x['streak']))

        mistakes = []
        for m in _list('mistakes'):
            mistakes.append({
                'id': m.get('id'), 'subject': m.get('subject') or '未分类',
                'text': m.get('text') or '', 'why': m.get('why') or '',
                'stage': int(m.get('stage') or 0), 'hits': int(m.get('hits') or 0),
                'next': m.get('next') or '', 'archived': bool(m.get('archived')),
                'due': bool(m.get('next') and str(m.get('next')) <= tk and not m.get('archived')),
                'at': m.get('at') or '',
            })
        mistakes.sort(key=lambda x: (x['archived'], x['next'] or '9999'))

        courses = [dict(c) for c in _list('courses')]
        courses.sort(key=lambda c: (int(c.get('day') or 0), str(c.get('start') or '')))

        goals = []
        for g in _list('goals'):
            steps = [dict(s) for s in (g.get('steps') or []) if isinstance(s, dict)]
            goals.append({
                'id': g.get('id'), 'title': g.get('title') or '',
                'why': g.get('why') or '', 'status': g.get('status') or 'active',
                'steps': steps,
                'doneSteps': sum(1 for s in steps if s.get('done')),
                'totalSteps': len(steps),
            })

        daylog_map = self.dsvc._map('daylog')

        snap.update({
            'checkinTasks': ck_tasks,
            'mistakes': mistakes,
            'courses': courses,
            'goals': goals,
            'daylog': daylog_map,
            'token': self.token,
            'apiBase': 'http://127.0.0.1:%d' % getattr(self, 'port', 18761),
        })
        return {'ok': True, 'state': snap}

    # ---------- 计划导入导出 ----------
    def export_plan(self):
        snap = self.dsvc.snapshot()
        return {
            "format": PLAN_FORMAT,
            "version": PLAN_VERSION,
            "exportedAt": datetime.now().isoformat(timespec="seconds"),
            "reviewPlans": (snap.get("reviewPlans") or {}).get("items") or [],
            "todos": snap.get("todos") or [],
        }

    def import_plan(self, plan):
        """把一份计划 JSON 幂等合入：复习计划走 review_plan_ai，待办逐条走 todo_add。"""
        if not isinstance(plan, dict) or plan.get("format") not in (None, PLAN_FORMAT):
            return {"ok": False, "err": "不是学习平台导出的计划文件"}
        out = {"ok": True, "review": None, "todos": [], "errors": []}
        reviews = plan.get("reviewPlans")
        if isinstance(reviews, list) and reviews:
            op = {"kind": "review_plan_ai", "items": reviews,
                  "op_id": _stable_op_id("import_review", reviews)}
            r = self.dsvc.apply(op)
            out["review"] = {"ok": r.get("ok"), "data": r.get("data"),
                             "summary": r.get("summary") or r.get("err")}
            if not r.get("ok"):
                out["errors"].append(r.get("err") or "复习计划导入失败")
        todos = plan.get("todos")
        if isinstance(todos, list):
            for t in todos[:100]:
                if not isinstance(t, dict):
                    continue
                text = str(t.get("text") or "").strip()
                if not text or t.get("done"):
                    continue
                payload = {"text": text, "date": str(t.get("date") or ""),
                           "at": str(t.get("at") or "")}
                r = self.dsvc.apply({"kind": "todo_add", **payload,
                                     "op_id": _stable_op_id("import_todo", payload)})
                out["todos"].append({"text": text, "ok": r.get("ok"),
                                     "already": bool(r.get("already") or r.get("dedup"))})
        return out

    # ---------- MCP tools/call ----------
    def mcp_call(self, name, arguments):
        args = arguments if isinstance(arguments, dict) else {}
        if name == "study_snapshot":
            return self.dsvc.snapshot()
        if name == "study_review_list":
            return self.dsvc.review_plans()
        if name == "study_import_plan":
            return self.import_plan(args.get("plan"))
        kind_map = {
            "study_review_add": "review_add",
            "study_review_update": "review_update",
            "study_review_done": "review_done",
            "study_review_delete": "review_delete",
            "study_review_plan": "review_plan_ai",
            "study_todo_add": "todo_add",
            "study_todo_done": "todo_done",
        }
        kind = kind_map.get(name)
        if not kind:
            return {"ok": False, "err": "不认识的工具：" + str(name)}
        op = {"kind": kind, **{k: v for k, v in args.items() if k != "op_id"}}
        op["op_id"] = str(args.get("op_id") or _stable_op_id(kind, op))
        return self.dsvc.apply(op)

    # ---------- HTTP 入口（由 static_server 路由过来） ----------
    def handle(self, method, path, body=b"", headers=None, query=None):
        """返回 (status, content_type, body_bytes)。"""
        query = query or {}
        path = str(path or "").split("?", 1)[0]
        method = str(method or "GET").upper()

        def resp(status, obj):
            data = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
            return status, "application/json; charset=utf-8", data

        if not self._authed(headers, query):
            return resp(401, {"ok": False, "err": "需要本机 token（X-Study-Token 或 ?token=）"})

        if method == "GET" and path == "/api/study/health":
            return resp(200, {"ok": True, "service": "whalepet-study", "version": PLAN_VERSION})
        if method == "GET" and path == "/api/study/state":
            return resp(200, self.full_state())
        if method == "GET" and path == "/api/study/snapshot":
            return resp(200, {"ok": True, "snapshot": self.dsvc.snapshot()})
        if method == "POST" and path == "/api/study/apply":
            try:
                op = json.loads(body.decode("utf-8") or "{}")
            except Exception:
                return resp(400, {"ok": False, "err": "请求体不是合法 JSON"})
            if not isinstance(op, dict) or not op.get("op_id"):
                return resp(400, {"ok": False, "err": "缺少 op_id（幂等操作 ID）"})
            return resp(200, self.dsvc.apply(op))
        if method == "GET" and path == "/api/study/export":
            return resp(200, {"ok": True, "plan": self.export_plan()})
        if method == "POST" and path == "/api/study/import":
            try:
                d = json.loads(body.decode("utf-8") or "{}")
            except Exception:
                return resp(400, {"ok": False, "err": "请求体不是合法 JSON"})
            plan = d.get("plan") if isinstance(d, dict) else None
            return resp(200, self.import_plan(plan))
        if method == "POST" and path == "/mcp":
            return self._handle_mcp(body)
        return resp(404, {"ok": False, "err": "没有这个接口：" + path})

    def _handle_mcp(self, body):
        def resp(status, obj):
            return status, "application/json; charset=utf-8", \
                json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")

        try:
            req = json.loads(body.decode("utf-8") or "{}")
        except Exception:
            return resp(400, {"jsonrpc": "2.0", "id": None,
                              "error": {"code": -32700, "message": "JSON 解析失败"}})
        rid = req.get("id") if isinstance(req, dict) else None
        m = str((req or {}).get("method") or "")
        params = (req or {}).get("params") or {}

        def ok(result):
            return resp(200, {"jsonrpc": "2.0", "id": rid, "result": result})

        def err(code, msg):
            return resp(200, {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": msg}})

        if m == "initialize":
            return ok({"protocolVersion": "2024-11-05",
                       "capabilities": {"tools": {"listChanged": False}},
                       "serverInfo": {"name": "whalepet-study", "version": "1.0"}})
        if m in ("notifications/initialized", "notifications/cancelled"):
            return resp(202, {})
        if m == "ping":
            return ok({})
        if m == "tools/list":
            return ok({"tools": MCP_TOOLS})
        if m == "tools/call":
            name = str(params.get("name") or "")
            args = params.get("arguments") or {}
            if name not in MCP_TOOL_NAMES:
                return err(-32602, "不认识的工具：" + name)
            try:
                result = self.mcp_call(name, args)
            except Exception as e:
                return err(-32603, "执行工具出错：" + str(e)[:120])
            text = json.dumps(result, ensure_ascii=False, default=str)
            return ok({"content": [{"type": "text", "text": text}],
                       "isError": result.get("ok") is False})
        return err(-32601, "不支持的方法：" + m)
