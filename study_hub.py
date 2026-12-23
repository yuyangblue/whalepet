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

from domain_service import mistake_kind, mistake_kind_label

TOKEN_FILE = "study_token.json"
PLAN_FORMAT = "whalepet-study-plan"
PLAN_VERSION = 1


def _week_of_day(week1, day_key):
    """第 1 周周一 + 某天 -> 第几周（1..30），算不出返回 None。"""
    try:
        a = datetime.strptime(str(week1 or "")[:10], "%Y-%m-%d").date()
        b = datetime.strptime(str(day_key or "")[:10], "%Y-%m-%d").date()
        n = (b - a).days // 7 + 1
        return n if 1 <= n <= 30 else None
    except Exception:
        return None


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


# ---------- MCP 工具清单（学习全模块：复习/待办/打卡/错题/专注/课表/目标/日志/导入导出） ----------
def _mcp_tool(name, desc, props=None, required=None):
    schema = {"type": "object", "properties": props or {}}
    if required:
        schema["required"] = required
    return {"name": name, "description": desc, "inputSchema": schema}


_STR = {"type": "string"}
_INT = {"type": "integer"}
_BOOL = {"type": "boolean"}
_STR_ARR = {"type": "array", "items": {"type": "string"}}

MCP_TOOLS = [
    _mcp_tool("study_snapshot", "读取完整学习快照：复习计划、待办、打卡、错题与疑惑、专注、课表、目标、倒数日、学习日志与今日/逾期统计。"),
    _mcp_tool("study_review_list", "只看学习计划列表（科目/章节/日期/提醒/完成状态/小阶段 stages 与完成数/记录 records/今日到期与逾期数）。"),
    _mcp_tool("study_review_add",
              "新增一条学习计划并排到某一天。subject=科目，chapter=章节/主题，date=复习日期 YYYY-MM-DD（必填），"
              "at=可选提醒时间 HH:MM 或 YYYY-MM-DDTHH:MM，note=备注，priority=0 普通/1 重要/2 紧急，"
              "stages=可选小阶段文字数组（如 [\"看例题\",\"默写公式\"]，后续可用 stage 工具打勾/删除）。",
              {"subject": _STR, "chapter": _STR, "date": {**_STR, "description": "YYYY-MM-DD，必填且必须是真实日期"},
               "at": {**_STR, "description": "提醒时间 HH:MM 或 YYYY-MM-DDTHH:MM，可空"},
               "note": _STR, "priority": _INT,
               "stages": {**_STR_ARR, "description": "可选：小阶段文字数组"}},
              ["date"]),
    _mcp_tool("study_review_update",
              "修改一条学习计划。id 从 study_review_list 拿；可改 subject/chapter/date/note/priority/done/at（传 at=\"\" 可清空提醒）。",
              {"id": _STR, "subject": _STR, "chapter": _STR, "date": _STR, "at": _STR,
               "note": _STR, "priority": _INT, "done": _BOOL}, ["id"]),
    _mcp_tool("study_review_done",
              "把一条学习计划标记完成或重新排上。id 从 study_review_list 拿，done=true 完成 / false 取消。",
              {"id": _STR, "done": _BOOL}, ["id"]),
    _mcp_tool("study_review_delete", "删除一条学习计划。id 从 study_review_list 拿。",
              {"id": _STR}, ["id"]),
    _mcp_tool("study_review_plan",
              "AI 帮用户批量排学习计划：items 每条 {subject, chapter, date, at?, note?, priority?, stages?}，"
              "stages 可带小阶段文字数组；按 科目+章节+日期+at 去重（同一天同一章想排两轮，给不同 at 即可）。",
              {"items": {"type": "array", "items": {"type": "object", "properties": {
                  "subject": _STR, "chapter": _STR, "date": _STR, "at": _STR,
                  "note": _STR, "priority": _INT,
                  "stages": {**_STR_ARR, "description": "可选：小阶段文字数组（如 [\"看例题\",\"默写公式\"]）"}}}}},
              ["items"]),
    _mcp_tool("study_review_shift",
              "批量调整学习计划日期：days 必填（整数，可负）。默认把所有未完成计划整体平移 date+days；"
              "only_overdue=true 时只顺延逾期未完成的（新日期=今天+days，days=0 即顺延到今天）；"
              "可用 ids 限定条目，include_done=true 才包含已完成。",
              {"days": _INT, "only_overdue": _BOOL, "ids": _STR_ARR, "include_done": _BOOL}, ["days"]),
    _mcp_tool("study_review_stage_add",
              "给学习计划加一个小阶段/子步骤。id=学习计划 id，text=阶段内容（如“看例题”“默写公式”）。",
              {"id": _STR, "text": _STR}, ["id", "text"]),
    _mcp_tool("study_review_stage_toggle",
              "勾选/取消勾选学习计划的小阶段，完成时记录 doneAt 并写入计划记录。id=计划 id，stage_id=小阶段 id；"
              "done 不传则切换状态。",
              {"id": _STR, "stage_id": _STR, "done": _BOOL}, ["id", "stage_id"]),
    _mcp_tool("study_review_stage_delete",
              "删除学习计划里的一个小阶段。id=计划 id，stage_id=小阶段 id。",
              {"id": _STR, "stage_id": _STR}, ["id", "stage_id"]),
    _mcp_tool("study_todo_list", "看待办列表与今日/逾期统计。"),
    _mcp_tool("study_todo_add", "新增一条学习待办。text=内容，date=YYYY-MM-DD，at=YYYY-MM-DDTHH:MM。",
              {"text": _STR, "date": _STR, "at": _STR}, ["text"]),
    _mcp_tool("study_todo_update",
              "修改一条待办（按 id 或 keyword 找到）。可改 text/date/at，clear_at=true 清提醒时间。",
              {"id": _STR, "keyword": _STR, "text": _STR, "date": _STR, "at": _STR,
               "clear_at": _BOOL}),
    _mcp_tool("study_todo_done",
              "完成一条待办（done=false 可把误点完成的待办恢复为未完成）。id、keyword 或 text（关键词）任选其一。",
              {"id": _STR, "keyword": _STR, "text": _STR, "done": _BOOL}),
    _mcp_tool("study_todo_delete", "删除一条待办。id 或 keyword 二选一。",
              {"id": _STR, "keyword": _STR}),
    _mcp_tool("study_checkin_list", "查看打卡习惯列表（连续天数/累计/今天是否已打）。"),
    _mcp_tool("study_checkin_add", "新增一个每日打卡习惯。name=名称。", {"name": _STR}, ["name"]),
    _mcp_tool("study_checkin_mark", "给打卡任务打今天的卡。id 或 keyword 二选一。",
              {"id": _STR, "keyword": _STR}),
    _mcp_tool("study_checkin_rename", "给打卡任务改名。id 或 keyword 定位，name=新名字。",
              {"id": _STR, "keyword": _STR, "name": _STR}, ["name"]),
    _mcp_tool("study_checkin_delete", "删除一个打卡任务（连同历史打卡记录）。", {"id": _STR}, ["id"]),
    _mcp_tool("study_mistake_list",
              "查看错题与疑惑列表（含 kind=mistake/doubt、下次复习日、阶段、到期状态）。"
              "可按 kind（mistake=错题，doubt=疑惑）、subject、due=true 筛选。",
              {"kind": _STR, "subject": _STR, "due": _BOOL}),
    _mcp_tool("study_mistake_add",
              "记一条错题或疑惑。kind=mistake（默认，做错的题）/doubt（没弄懂的疑惑）；"
              "text=题目/错在哪或疑惑内容，subject=科目，why=错因/正确思路或卡点（可选）。",
              {"text": _STR, "subject": _STR, "why": _STR, "kind": _STR}, ["text"]),
    _mcp_tool("study_mistake_review",
              "把一条错题或疑惑过一遍（按间隔进入下一档或归档）。id 从列表拿。",
              {"id": _STR}, ["id"]),
    _mcp_tool("study_mistake_delete", "删除一条错题或疑惑。", {"id": _STR}, ["id"]),
    _mcp_tool("study_focus_status", "查看当前专注状态：正在走/暂停/结束后待决定、今日与本周专注统计。"),
    _mcp_tool("study_focus_start",
              "开始一轮专注。默认倒计时：minutes=分钟数（默认25）；传 countup=true 改成正计时"
              "（从 0 开始，不暂停就一直累计，忽略 minutes）。绑定可选：不传=自由专注，"
              "传 plan_id 绑到一条学习计划（可在任务详情进入专注），传 id/keyword/text 绑待办，"
              "传 ck_id 绑打卡；free=true 强制自由专注。",
              {"minutes": _INT, "countup": _BOOL, "plan_id": _STR, "id": _STR, "keyword": _STR,
               "text": _STR, "task": _STR, "ck_id": _STR, "free": _BOOL}),
    _mcp_tool("study_focus_pause", "暂停当前专注（正计时暂停期间不累计时长）。", {"at": _INT}),
    _mcp_tool("study_focus_resume", "继续暂停中的专注（正计时从暂停的累计时长接着往上走）。", {"at": _INT}),
    _mcp_tool("study_focus_end",
              "结束当前专注并生成一条专注记录。正计时按实际累计秒数记 sec；"
              "关联学习计划时会同时把本轮专注记录写进计划记录。",
              {"at": _INT}),
    _mcp_tool("study_focus_cancel", "放弃/收起当前专注轮次（不记记录）。", {"at": _INT}),
    _mcp_tool("study_focus_recall", "给某轮专注写/清空回顾。text=回顾内容，at=轮次时间戳（默认今天最后一轮），base_rev 防覆盖。",
              {"text": _STR, "at": _INT, "base_rev": _INT}),
    _mcp_tool("study_focus_result_save",
              "记录/修改/清空某轮专注的成果（可选）：text=文字，images=图片引用数组"
              "（/api/study/upload_image 返回的 {file,name,mime}）；text 与 images 都为空即清空。"
              "at=轮次时间戳，省略默认当前轮或今天最后一轮。",
              {"at": _INT, "text": _STR,
               "images": {"type": "array", "items": {"type": "object"}}}),
    _mcp_tool("study_focus_decide", "对刚结束的专注做决定。action=done 完成待办 / again 再来一轮 / later 等下再说。",
              {"action": {**_STR, "enum": ["done", "again", "later"]}, "at": _INT}, ["action"]),
    _mcp_tool("study_course_list", "查看课表（按星期/节次，含 weeks/rawWeek 周次；按第 1 周 week1 换算当前周）。"),
    _mcp_tool("study_course_add",
              "加一门课。name=课程名，day=1..7（周一到周日），start=HH:MM；可选 end/place；"
              "周次可传 weeks 数组（如 [1,2,3,4,6,7,8]）或 rawWeek 文本（如 '1-8周'、'1-4周,6-8周'、'单周'，不传=每周）。",
              {"name": _STR, "day": _INT, "start": _STR, "end": _STR, "place": _STR,
               "weeks": _STR_ARR, "rawWeek": _STR}, ["name", "day", "start"]),
    _mcp_tool("study_course_update",
              "改课表条目（按 id 或 keyword 定位课程名）。可改 name/day/start/end/place/weeks/rawWeek。",
              {"id": _STR, "keyword": _STR, "name": _STR, "day": _INT, "start": _STR,
               "end": _STR, "place": _STR, "weeks": _STR_ARR, "rawWeek": _STR}),
    _mcp_tool("study_course_delete", "删掉课表里的一门课。id 或 keyword（课程名）二选一。",
              {"id": _STR, "keyword": _STR}),
    _mcp_tool("study_goal_list", "查看目标列表（含步骤、完成进度与状态）。"),
    _mcp_tool("study_goal_add", "新增一个目标。title（兼容别名 text）=目标名，why=原因，steps=步骤文本数组。",
              {"title": _STR, "text": _STR, "why": _STR, "steps": _STR_ARR}, []),
    _mcp_tool("study_goal_update",
              "更新目标（按 id 或 keyword/title 定位）。可 add_step=加一步，done_step=划掉匹配的一步，"
              "status=active/paused/done，why=更新原因。",
              {"id": _STR, "keyword": _STR, "title": _STR, "add_step": _STR,
               "done_step": _STR, "status": _STR, "why": _STR}),
    _mcp_tool("study_goal_done", "把目标标成完成（done=false 重新开始）。id 或 keyword 定位。",
              {"id": _STR, "keyword": _STR, "title": _STR, "done": _BOOL}),
    _mcp_tool("study_goal_delete", "删除一个目标。id 或 keyword 定位。",
              {"id": _STR, "keyword": _STR, "title": _STR}),
    _mcp_tool("study_daylog_list", "查看每日学习日志（按日期）。"),
    _mcp_tool("study_daylog_add",
              "记/改一条每日学习日志。day=YYYY-MM-DD（默认今天，兼容 date），study_min/play_min=分钟，"
              "topics=学了什么数组，note=备注，mode=add 累加（默认）/set 覆盖。",
              {"day": _STR, "date": _STR, "study_min": _INT, "play_min": _INT,
               "topics": _STR_ARR, "note": _STR, "mode": _STR}, []),
    _mcp_tool("study_due_add", "加一个倒数日。name=事件名，date=YYYY-MM-DD。",
              {"name": _STR, "date": _STR}, ["name", "date"]),
    _mcp_tool("study_due_update", "改倒数日（keyword 或 id 定位，可改 name/date）。",
              {"id": _STR, "keyword": _STR, "name": _STR, "date": _STR}),
    _mcp_tool("study_due_delete", "删一个倒数日（keyword 或 id 定位）。",
              {"id": _STR, "keyword": _STR}),
    _mcp_tool("study_export_plan", "导出整份学习计划 JSON（复习计划+待办）。"),
    _mcp_tool("study_import_plan",
              "导入一份学习平台导出的计划 JSON（plan 字段是导出文件格式），幂等合入复习计划与待办。",
              {"plan": {"type": "object"}}, ["plan"]),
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

    # ---------- 学习平台完整状态（6 大模块） ----------
    def full_state(self):
        """给独立学习平台窗口的一次性快照：在 dsvc.snapshot() 基础上补齐
        错题本、课表、目标、复盘/自述、打卡连续天数等完整数据。

        写操作仍统一走 /api/study/apply -> DomainService.apply，不另开写入口。
        """
        snap = self.dsvc.snapshot()
        _list = self.dsvc._list
        tk = snap.get('now', {}).get('date') or ''
        data_obj = self.dsvc._data_obj()
        week1 = str(data_obj.get('week1') or '')
        term = str(data_obj.get('whuTerm') or '')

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
            kind = mistake_kind(m.get('kind'))
            mistakes.append({
                'id': m.get('id'), 'subject': m.get('subject') or '未分类',
                'kind': kind, 'kindLabel': mistake_kind_label(kind),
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
            'week1': week1,
            'currentWeek': _week_of_day(week1, tk),
            'term': term,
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

    def _filter_mistakes(self, items, args):
        """按 kind/subject/due 过滤错题与疑惑（MCP 与 REST 共用）。"""
        out = list(items or [])
        args = args if isinstance(args, dict) else {}
        kind_raw = str(args.get('kind') or args.get('type') or '').strip()
        if kind_raw and kind_raw.lower() not in ('all', '全部'):
            k = mistake_kind(kind_raw)
            out = [x for x in out if mistake_kind(x.get('kind')) == k]
        subject = str(args.get('subject') or '').strip()
        if subject:
            out = [x for x in out if subject in str(x.get('subject') or '')]
        due = args.get('due')
        if due is True or str(due or '').strip().lower() in ('1', 'true', 'yes', 'on'):
            out = [x for x in out if x.get('due')]
        return out

    def _full_snapshot(self):
        """snapshot 补齐打卡/错题与疑惑/课表/目标/日志等完整数据（MCP/REST 共用）。"""
        snap = dict(self.dsvc.snapshot())
        try:
            full = self.full_state().get('state') or {}
        except Exception:
            full = {}
        for k in ('checkinTasks', 'mistakes', 'courses', 'goals', 'daylog',
                  'dues', 'token', 'apiBase'):
            if k in full:
                snap[k] = full[k]
        return snap

    # ---------- MCP tools/call ----------
    def mcp_call(self, name, arguments):
        args = arguments if isinstance(arguments, dict) else {}
        if name == "study_snapshot":
            return self._full_snapshot()
        if name == "study_review_list":
            rp = self.dsvc.review_plans()
            return {"ok": True, **rp}
        if name == "study_todo_list":
            snap = self.dsvc.snapshot()
            return {"ok": True, "items": snap.get("todos") or [],
                    "today": snap.get("today") or [], "overdue": snap.get("overdue") or []}
        if name == "study_checkin_list":
            st = self.full_state().get("state") or {}
            return {"ok": True, "items": st.get("checkinTasks") or []}
        if name == "study_mistake_list":
            st = self.full_state().get("state") or {}
            all_items = st.get("mistakes") or []
            items = self._filter_mistakes(all_items, args)
            return {"ok": True, "items": items,
                    "counts": {"total": len(all_items),
                               "mistake": sum(1 for x in all_items if x.get("kind") != "doubt"),
                               "doubt": sum(1 for x in all_items if x.get("kind") == "doubt"),
                               "archived": sum(1 for x in all_items if x.get("archived"))}}
        if name == "study_course_list":
            st = self.full_state().get("state") or {}
            return {"ok": True, "items": st.get("courses") or []}
        if name == "study_goal_list":
            st = self.full_state().get("state") or {}
            return {"ok": True, "items": st.get("goals") or []}
        if name == "study_daylog_list":
            st = self.full_state().get("state") or {}
            return {"ok": True, "items": st.get("daylog") or {}}
        if name == "study_focus_status":
            snap = self.dsvc.snapshot()
            return {"ok": True, "focus": snap.get("focus"), "ended": snap.get("ended"),
                    "focusToday": snap.get("focusToday") or {},
                    "focusRounds": snap.get("focusRounds") or []}
        if name == "study_export_plan":
            return {"ok": True, "plan": self.export_plan()}
        if name == "study_import_plan":
            return self.import_plan(args.get("plan"))
        kind_map = {
            "study_review_add": "review_add",
            "study_review_update": "review_update",
            "study_review_done": "review_done",
            "study_review_delete": "review_delete",
            "study_review_plan": "review_plan_ai",
            "study_review_shift": "review_shift",
            "study_review_stage_add": "review_stage_add",
            "study_review_stage_toggle": "review_stage_toggle",
            "study_review_stage_delete": "review_stage_delete",
            "study_todo_add": "todo_add",
            "study_todo_update": "todo_update",
            "study_todo_done": "todo_done",
            "study_todo_delete": "todo_delete",
            "study_checkin_add": "checkin_add",
            "study_checkin_mark": "checkin_mark",
            "study_checkin_rename": "checkin_rename",
            "study_checkin_delete": "checkin_delete",
            "study_mistake_add": "mistake_add",
            "study_mistake_review": "mistake_review",
            "study_mistake_delete": "mistake_delete",
            "study_focus_start": "focus_start",
            "study_focus_pause": "focus_pause",
            "study_focus_resume": "focus_resume",
            "study_focus_end": "focus_end",
            "study_focus_cancel": "focus_cancel",
            "study_focus_recall": "focus_recall",
            "study_focus_result_save": "focus_result_save",
            "study_focus_decide": "focus_decide",
            "study_course_add": "course_add",
            "study_course_update": "course_update",
            "study_course_delete": "course_delete",
            "study_goal_add": "goal_add",
            "study_goal_update": "goal_update",
            "study_goal_done": "goal_done",
            "study_goal_delete": "goal_delete",
            "study_daylog_add": "daylog_add",
            "study_due_add": "due_add",
            "study_due_update": "due_update",
            "study_due_delete": "due_delete",
        }
        kind = kind_map.get(name)
        if not kind:
            return {"ok": False, "code": "E_VALIDATION", "err": "不认识的工具：" + str(name)}
        raw = {k: v for k, v in args.items() if k != "op_id"}
        # MCP 的 study_mistake_add 用 kind 区分错题/疑惑；apply 顶层的 kind 是操作名，这里改名为 item_kind
        if name == "study_mistake_add" and "kind" in raw:
            raw["item_kind"] = raw.pop("kind")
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
        if method == "GET" and path == "/api/study/state":
            return resp(200, self.full_state())
        if method == "GET" and path == "/api/study/snapshot":
            return resp(200, {"ok": True, "snapshot": self._full_snapshot()})
        if method == "GET" and path in ("/api/study/review", "/api/study/reviews"):
            return resp(200, {"ok": True, **self.dsvc.review_plans()})
        if method == "GET" and path in ("/api/study/todo", "/api/study/todos"):
            snap = self.dsvc.snapshot()
            return resp(200, {"ok": True, "items": snap.get("todos") or [],
                              "today": snap.get("today") or [],
                              "overdue": snap.get("overdue") or []})
        if method == "GET" and path in ("/api/study/checkin", "/api/study/checkins"):
            st = self.full_state().get("state") or {}
            return resp(200, {"ok": True, "items": st.get("checkinTasks") or []})
        if method == "GET" and path in ("/api/study/mistake", "/api/study/mistakes"):
            st = self.full_state().get("state") or {}
            items = self._filter_mistakes(st.get("mistakes") or [], query)
            return resp(200, {"ok": True, "items": items})
        if method == "GET" and path in ("/api/study/course", "/api/study/courses"):
            st = self.full_state().get("state") or {}
            return resp(200, {"ok": True, "items": st.get("courses") or []})
        if method == "GET" and path in ("/api/study/goal", "/api/study/goals"):
            st = self.full_state().get("state") or {}
            return resp(200, {"ok": True, "items": st.get("goals") or []})
        if method == "GET" and path in ("/api/study/due", "/api/study/dues"):
            snap = self._full_snapshot()
            return resp(200, {"ok": True, "items": snap.get("dues") or []})
        if method == "GET" and path in ("/api/study/daylog", "/api/study/daylogs"):
            logs = self.dsvc._map("daylog")
            day = str(query.get("day") or "").strip()
            if day:
                return resp(200, {"ok": True, "day": day, "entry": logs.get(day)})
            return resp(200, {"ok": True, "items": logs})
        if method == "GET" and path in ("/api/study/focus", "/api/study/focus/status"):
            snap = self.dsvc.snapshot()
            return resp(200, {"ok": True, "focus": snap.get("focus"),
                              "ended": snap.get("ended"),
                              "focusToday": snap.get("focusToday") or {},
                              "focusRounds": snap.get("focusRounds") or []})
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
        # v260：小阶段的 REST 便捷写入（供不接 MCP 的 AI 直接调用；op_id 可省略）
        stage_paths = {
            "/api/study/review/stage_add": "review_stage_add",
            "/api/study/review/stage_toggle": "review_stage_toggle",
            "/api/study/review/stage_delete": "review_stage_delete",
        }
        if method == "POST" and path in stage_paths:
            try:
                data = json.loads(body.decode("utf-8") or "{}")
            except Exception:
                return resp(400, {"ok": False, "code": "E_BAD_REQUEST",
                                  "err": "请求体不是合法 JSON"})
            if not isinstance(data, dict):
                return resp(400, {"ok": False, "code": "E_BAD_REQUEST",
                                  "err": "请求体要是 JSON 对象"})
            kind = stage_paths[path]
            op = {"kind": kind, **{k: v for k, v in data.items() if k != "op_id"}}
            op["op_id"] = str(data.get("op_id") or ("rest:%s:%s" % (kind, secrets.token_hex(8))))
            res = self.dsvc.apply(op)
            return resp(200, res)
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
