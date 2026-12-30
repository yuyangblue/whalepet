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

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from datetime import datetime
from pathlib import Path

from domain.study_query import StudyQuery, _week_of_day

TOKEN_FILE = "study_token.json"
PLAN_FORMAT = "whalepet-study-plan"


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


# ---------- 接口清单来自单一事实来源 study_registry.py ----------
from domain.study_registry import (  # noqa: E402
    PLAN_VERSION, APPLY_OPS, META_MCP_TOOLS, MCP_TOOLS, MCP_TOOL_NAMES,
    REST_OPS, REST_SPEC_BY_KIND, MCP_APPLY_SPEC_BY_NAME, REST_CATALOG,
    validate_registry,
)
validate_registry()
def _stable_op_id(kind, payload):
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return "ext:" + kind + ":" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


class StudyHub:
    """把 DomainService 包装成本机 HTTP / MCP 接口；不碰窗口，线程安全。"""

    def __init__(self, dsvc, app_dir):
        self.dsvc = dsvc
        self.app_dir = app_dir
        self.token = ensure_token(app_dir)
        self.query = StudyQuery(self)

    # ---------- 只读查询：薄委托给 study_query.StudyQuery ----------
    # 保留原有方法名，供 REST / MCP 路由与既有测试兼容；业务查询实现不再放在传输入口里。
    def full_state(self):
        return self.query.full_state()

    def _filter_mistakes(self, items, args):
        return self.query._filter_mistakes(items, args)

    def mistake_detail(self, mid):
        return self.query.mistake_detail(mid)

    def todo_detail(self, query):
        return self.query.todo_detail(query)

    def today_overview(self):
        return self.query.today_overview()

    def _full_snapshot(self):
        return self.query._full_snapshot()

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

    # ---------- v264：专注成果图片上传与读取 ----------
    _FOCUS_MEDIA_RE = re.compile(r"^focus/[a-f0-9]{16,64}\.(jpg|jpeg|png|webp|gif)$")
    _MEDIA_MIME = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
                   "webp": "image/webp", "gif": "image/gif"}

    def upload_focus_image(self, payload):
        """把前端压缩后的 data URL 存进 app_dir/study_uploads/focus/，返回图片引用。"""
        if not isinstance(payload, dict):
            return {"ok": False, "code": "E_VALIDATION", "err": "上传内容要是 JSON 对象"}
        data_url = str(payload.get("data") or "")
        m = re.match(r"^data:image/(?:png|jpeg|jpg|webp|gif);base64,(.+)$", data_url, re.S)
        if not m:
            return {"ok": False, "code": "E_VALIDATION", "err": "只支持 png / jpg / webp / gif 图片"}
        b64 = re.sub(r"\s+", "", m.group(1))
        try:
            raw = base64.b64decode(b64, validate=False)
        except Exception:
            return {"ok": False, "code": "E_VALIDATION", "err": "图片数据损坏了，换一张试试"}
        if not raw:
            return {"ok": False, "code": "E_VALIDATION", "err": "图片是空的"}
        if len(raw) > 6 * 1024 * 1024:
            return {"ok": False, "code": "E_VALIDATION", "err": "单张图片不能超过 6MB"}
        if raw.startswith(b"\xff\xd8\xff"):
            ext, mime = "jpg", "image/jpeg"
        elif raw.startswith(b"\x89PNG\r\n\x1a\n"):
            ext, mime = "png", "image/png"
        elif raw[:6] in (b"GIF87a", b"GIF89a"):
            ext, mime = "gif", "image/gif"
        elif len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
            ext, mime = "webp", "image/webp"
        else:
            return {"ok": False, "code": "E_VALIDATION", "err": "图片内容不认识，换一张试试"}
        raw_name = str(payload.get("name") or "").replace("\\", "/").split("/")[-1].strip()
        safe_name = re.sub(r'[<>:"|?*\x00-\x1f]', "_", raw_name)[:120] or ("image." + ext)
        rel = "focus/%s.%s" % (secrets.token_hex(12), ext)
        try:
            folder = Path(self.app_dir) / "study_uploads" / "focus"
            folder.mkdir(parents=True, exist_ok=True)
            (Path(self.app_dir) / "study_uploads" / rel).write_bytes(raw)
        except Exception as e:
            return {"ok": False, "code": "E_IO", "err": "图片保存失败：" + str(e)[:80]}
        return {"ok": True, "image": {"file": rel, "name": safe_name,
                                      "mime": mime, "size": len(raw)}}

    def _serve_media(self, rel):
        rel = str(rel or "").replace("\\", "/").lstrip("/")
        m = self._FOCUS_MEDIA_RE.match(rel)
        if not m:
            return 404, "application/json; charset=utf-8", \
                json.dumps({"ok": False, "code": "E_NOTFOUND", "err": "图片不存在"},
                           ensure_ascii=False).encode("utf-8")
        p = Path(self.app_dir) / "study_uploads" / rel
        try:
            raw = p.read_bytes()
        except Exception:
            return 404, "application/json; charset=utf-8", \
                json.dumps({"ok": False, "code": "E_NOTFOUND", "err": "图片不存在"},
                           ensure_ascii=False).encode("utf-8")
        return 200, self._MEDIA_MIME.get(m.group(1), "application/octet-stream"), raw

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
            return {"ok": False, "code": "E_VALIDATION",
                    "err": "不是学习平台导出的计划文件"}
        out = {"ok": True, "review": None, "todos": [], "errors": []}
        reviews = plan.get("reviewPlans")
        if isinstance(reviews, list) and reviews:
            op = {"kind": "review_plan_ai", "items": reviews,
                  "op_id": _stable_op_id("import_review", reviews)}
            r = self.dsvc.apply(op)
            data = r.get("data") or {}
            out["review"] = {"ok": r.get("ok"), "data": data,
                             "summary": r.get("summary") or r.get("err")}
            if not r.get("ok"):
                out["errors"].append(r.get("err") or "复习计划导入失败")
            for e in (data.get("errors") or []):
                out["errors"].append("复习条目：%s" % e)
        todos = plan.get("todos")
        if isinstance(todos, list):
            for t in todos[:100]:
                if not isinstance(t, dict):
                    out["errors"].append("待办条目不是对象")
                    continue
                text = str(t.get("text") or "").strip()
                if not text or t.get("done"):
                    continue
                payload = {"text": text, "date": str(t.get("date") or ""),
                           "at": str(t.get("at") or "")}
                r = self.dsvc.apply({"kind": "todo_add", **payload,
                                     "op_id": _stable_op_id("import_todo", payload)})
                item = {"text": text, "ok": r.get("ok"),
                        "already": bool(r.get("already") or r.get("dedup"))}
                if not r.get("ok"):
                    item["err"] = r.get("err") or r.get("summary") or "导入失败"
                    out["errors"].append("待办「%s」：%s" % (text[:20], item["err"]))
                out["todos"].append(item)
        if not isinstance(reviews, list) and not isinstance(todos, list):
            out["errors"].append("计划里没有 reviewPlans / todos 字段，没导入任何内容")
        elif not (reviews if isinstance(reviews, list) else []) and \
                not (todos if isinstance(todos, list) else []):
            out["errors"].append("计划里没有可导入的条目")
        out["ok"] = not out["errors"]
        if not out["ok"]:
            out["err"] = "；".join(out["errors"][:3])[:200]
            out["code"] = "E_VALIDATION"
        return out


    # ---------- MCP tools/call ----------
    def mcp_call(self, name, arguments):
        args = arguments if isinstance(arguments, dict) else {}
        if name == "study_snapshot":
            return self.query._full_snapshot()
        if name == "study_today":
            return self.query.today_overview()
        if name == "study_review_list":
            return self.query.review_plans()
        if name == "study_todo_list":
            return self.query.todo_list()
        if name == "study_todo_detail":
            return self.query.todo_detail(args)
        if name == "study_checkin_list":
            return self.query.checkin_list()
        if name == "study_checkin_detail":
            cid = str(args.get("id") or "").strip()
            kw = str(args.get("keyword") or args.get("name") or "").strip()
            if not cid and kw:
                items = (self.query.checkin_list() or {}).get("items") or []
                exact = [c for c in items if str(c.get("name") or "") == kw]
                part = [c for c in items if kw in str(c.get("name") or "")]
                hit = exact if len(exact) == 1 else (part if len(part) == 1 else [])
                if not hit:
                    return {"ok": False, "code": "E_CONFLICT" if (exact or part) else "E_NOTFOUND",
                            "err": "没找到或匹配多个打卡任务：" + kw}
                cid = str(hit[0].get("id") or "")
            return self.query.checkin_detail(cid)
        if name == "study_checkin_focus":
            ck_id = str(args.get("id") or args.get("ck_id") or args.get("checkin_id") or "").strip()
            ck_kw = str(args.get("keyword") or args.get("name") or args.get("ck_keyword") or "").strip()
            if not ck_id and not ck_kw:
                return {"ok": False, "code": "E_VALIDATION", "err": "要指定打卡 id 或 keyword"}
            op = {"kind": "focus_start", "countup": True, "free": False}
            if ck_id:
                op["ck_id"] = ck_id
            if ck_kw:
                op["ck_keyword"] = ck_kw
            op["op_id"] = str(args.get("op_id") or
                              ("mcp:checkin_focus:%s" % secrets.token_hex(8)))
            return self.dsvc.apply(op)
        if name == "study_mistake_detail":
            return self.query.mistake_detail(args.get("id"))
        if name == "study_mistake_list":
            return self.query.mistake_list(args)
        if name == "study_course_list":
            return self.query.course_list()
        if name == "study_goal_list":
            return self.query.goal_list()
        if name == "study_daylog_list":
            return self.query.daylog_list()
        if name == "study_focus_status":
            return self.query.focus_status()
        if name == "study_export_plan":
            return {"ok": True, "plan": self.export_plan()}
        if name == "study_import_plan":
            return self.import_plan(args.get("plan"))
        spec = MCP_APPLY_SPEC_BY_NAME.get(name)
        if not spec:
            return {"ok": False, "code": "E_VALIDATION", "err": "不认识的工具：" + str(name)}
        kind = spec["kind"]
        raw = {k: v for k, v in args.items() if k != "op_id"}
        # 错题/疑惑的 kind 是条目类型，apply 顶层 kind 是操作名 -> 按注册表改名
        for src, dst in (spec.get("arg_rename") or {}).items():
            if src in raw:
                raw[dst] = raw.pop(src)
        op = {"kind": kind, **raw}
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
            return resp(401, {"ok": False, "code": "E_AUTH",
                              "err": "需要本机 token（X-Study-Token 或 ?token=）"})

        if method == "GET" and path.startswith("/api/study/media/"):
            return self._serve_media(path[len("/api/study/media/"):])
        if method == "POST" and path == "/api/study/upload_image":
            if len(body or b"") > 12 * 1024 * 1024:
                return resp(413, {"ok": False, "code": "E_TOO_LARGE",
                                  "err": "图片太大了，请选小一点的图片"})
            try:
                data = json.loads(body.decode("utf-8") or "{}")
            except Exception:
                return resp(400, {"ok": False, "code": "E_BAD_REQUEST",
                                  "err": "请求体不是合法 JSON"})
            return resp(200, self.upload_focus_image(data))
        if method == "GET" and path == "/api/study/health":
            return resp(200, {"ok": True, "service": "whalepet-study", "version": PLAN_VERSION})
        if method == "GET" and path == "/api/study/domain":
            domain = str(query.get("domain") or "").strip()
            defaults = {
                "todos": [], "dues": [], "focus": [], "focus_live": {},
                "courses": [], "checkins": {}, "checkin_tasks": [],
                "memory": [], "persona": {},
            }
            if domain not in defaults:
                return resp(404, {"ok": False, "code": "E_NOTFOUND",
                                  "err": "没有这个领域：" + domain})
            items, rev = self.dsvc.store.read_domain_versioned(domain, defaults[domain])
            return resp(200, {"ok": True, "domain": domain, "items": items, "rev": rev})
        if method == "GET" and path == "/api/study/capabilities":
            return resp(200, {"ok": True, "version": PLAN_VERSION, "rest": REST_CATALOG,
                              "mcp": [{"name": t["name"], "description": t.get("description") or "",
                                       "inputSchema": t.get("inputSchema") or {}} for t in MCP_TOOLS]})
        if method == "GET" and path in ("/api/study/today", "/api/study/reminders"):
            ov = self.query.today_overview()
            if str(query.get("compact") or "").lower() in ("1", "true", "yes"):
                return resp(200, {"ok": True, "date": ov["date"], "hm": ov["hm"],
                                  "summary": ov["summary"], "reminders": ov["reminders"]})
            return resp(200, ov)
        if method == "GET" and path == "/api/study/state":
            return resp(200, self.query.full_state())
        if method == "GET" and path == "/api/study/snapshot":
            return resp(200, {"ok": True, "snapshot": self.query._full_snapshot()})
        if method == "GET" and path in ("/api/study/review", "/api/study/reviews"):
            return resp(200, self.query.review_plans())
        if method == "GET" and path in ("/api/study/todo/detail", "/api/study/todos/detail"):
            out = self.query.todo_detail(query)
            return resp(200 if out.get("ok") else 404, out)
        if method == "GET" and path in ("/api/study/todo", "/api/study/todos"):
            return resp(200, self.query.todo_list())
        if method == "GET" and path in ("/api/study/checkin/detail", "/api/study/checkins/detail"):
            qid = str(query.get("id") or "").strip()
            kw = str(query.get("keyword") or "").strip()
            if not qid and kw:
                out_l = self.query.checkin_list().get("items") or []
                part = [c for c in out_l if kw in str(c.get("name") or "")]
                if len(part) == 1:
                    qid = str(part[0].get("id") or "")
            out = self.query.checkin_detail(qid)
            return resp(200 if out.get("ok") else 404, out)
        if method == "GET" and path in ("/api/study/checkin", "/api/study/checkins"):
            return resp(200, self.query.checkin_list())
        if method == "GET" and path in ("/api/study/mistake/detail", "/api/study/mistakes/detail"):
            out = self.query.mistake_detail(query.get("id"))
            return resp(200 if out.get("ok") else 404, out)
        if method == "GET" and path.startswith("/api/study/mistakes/"):
            hit = self.query.mistake_detail(path[len("/api/study/mistakes/"):])
            return resp(200 if hit.get("ok") else 404, hit)
        if method == "GET" and path in ("/api/study/mistake", "/api/study/mistakes"):
            out = self.query.mistake_list(query)
            return resp(200, {"ok": True, "items": out["items"]})
        if method == "GET" and path in ("/api/study/course", "/api/study/courses"):
            return resp(200, self.query.course_list())
        if method == "GET" and path in ("/api/study/goal", "/api/study/goals"):
            return resp(200, self.query.goal_list())
        if method == "GET" and path in ("/api/study/due", "/api/study/dues"):
            return resp(200, self.query.due_list())
        if method == "GET" and path in ("/api/study/daylog", "/api/study/daylogs"):
            return resp(200, self.query.daylog_entry(query.get("day")))
        if method == "GET" and path in ("/api/study/focus", "/api/study/focus/status"):
            return resp(200, self.query.focus_status())
        if method == "POST" and path == "/api/study/apply":
            try:
                op = json.loads(body.decode("utf-8") or "{}")
            except Exception:
                return resp(400, {"ok": False, "code": "E_BAD_REQUEST",
                                  "err": "请求体不是合法 JSON"})
            if not isinstance(op, dict) or not op.get("op_id"):
                return resp(400, {"ok": False, "code": "E_BAD_REQUEST",
                                  "err": "缺少 op_id（幂等操作 ID）"})
            return resp(200, self.dsvc.apply(op))
        # 全模块 REST 便捷写入（含 v260 小阶段；供不接 MCP 的 AI/脚本直接调用；op_id 可省略）
        if method == "POST" and path in REST_OPS:
            try:
                data = json.loads(body.decode("utf-8") or "{}")
            except Exception:
                return resp(400, {"ok": False, "code": "E_BAD_REQUEST",
                                  "err": "请求体不是合法 JSON"})
            if not isinstance(data, dict):
                return resp(400, {"ok": False, "code": "E_BAD_REQUEST",
                                  "err": "请求体要是 JSON 对象"})
            kind = REST_OPS[path]
            raw = {k: v for k, v in data.items() if k != "op_id"}
            # 便捷路径按注册表重命名参数（如 mistake/add 的 kind -> item_kind）
            spec = REST_SPEC_BY_KIND.get(kind) or {}
            for src, dst in (spec.get("rest_arg_rename") or {}).items():
                if src in raw:
                    raw[dst] = raw.pop(src)
            op = {"kind": kind, **raw}
            op["op_id"] = str(data.get("op_id") or
                              ("rest:%s:%s" % (kind, secrets.token_hex(8))))
            return resp(200, self.dsvc.apply(op))
        if method == "POST" and path in ("/api/study/checkin/focus", "/api/study/checkins/focus"):
            try:
                data = json.loads(body.decode("utf-8") or "{}")
            except Exception:
                return resp(400, {"ok": False, "code": "E_BAD_REQUEST",
                                  "err": "请求体不是合法 JSON"})
            if not isinstance(data, dict):
                return resp(400, {"ok": False, "code": "E_BAD_REQUEST",
                                  "err": "请求体要是 JSON 对象"})
            ck_id = str(data.get("id") or data.get("ck_id") or "").strip()
            ck_kw = str(data.get("keyword") or data.get("name") or "").strip()
            if not ck_id and not ck_kw:
                return resp(200, {"ok": False, "code": "E_VALIDATION",
                                  "err": "要指定打卡 id 或 keyword"})
            op = {"kind": "focus_start", "countup": True, "free": False}
            if ck_id:
                op["ck_id"] = ck_id
            if ck_kw:
                op["ck_keyword"] = ck_kw
            op["op_id"] = str(data.get("op_id") or
                              ("rest:checkin_focus:%s" % secrets.token_hex(8)))
            return resp(200, self.dsvc.apply(op))
        if method == "GET" and path == "/api/study/export":
            return resp(200, {"ok": True, "plan": self.export_plan()})
        if method == "POST" and path == "/api/study/import":
            try:
                d = json.loads(body.decode("utf-8") or "{}")
            except Exception:
                return resp(400, {"ok": False, "code": "E_BAD_REQUEST",
                                  "err": "请求体不是合法 JSON"})
            plan = d.get("plan") if isinstance(d, dict) else None
            return resp(200, self.import_plan(plan))
        if method == "POST" and path == "/api/study/import_schedule":
            try:
                data = json.loads(body.decode("utf-8") or "{}")
            except Exception:
                return resp(400, {"ok": False, "code": "E_BAD_REQUEST", "err": "请求体不是合法 JSON"})
            raw = data.get("raw") if isinstance(data, dict) else None
            try:
                from domain import schedule_import
                rows, err, rep = schedule_import.import_schedule(raw)
            except Exception as exc:  # noqa: BLE001
                return resp(200, {"ok": False, "err": "解析出错：%s" % str(exc)[:160]})
            if err:
                return resp(200, {"ok": False, "err": err, "report": rep})
            return resp(200, {"ok": True, "courses": rows, "report": rep})
        if method == "POST" and path == "/api/study/whu_parse":
            try:
                data = json.loads(body.decode("utf-8") or "{}")
            except Exception:
                return resp(400, {"ok": False, "code": "E_BAD_REQUEST", "err": "请求体不是合法 JSON"})
            payload = data.get("payload") if isinstance(data, dict) and "payload" in data else data
            try:
                from domain import whu_import
                courses, rep = whu_import.normalize(payload)
            except Exception as exc:  # noqa: BLE001
                return resp(200, {"ok": False, "err": "解析出错：%s" % str(exc)[:160]})
            if not courses:
                return resp(200, {"ok": False, "err": "这一页没读到课程", "report": rep})
            return resp(200, {"ok": True, "courses": courses, "report": rep})
        if method == "POST" and path == "/mcp":
            return self._handle_mcp(body)
        return resp(404, {"ok": False, "code": "E_NOTFOUND",
                          "err": "没有这个接口：" + path})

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
