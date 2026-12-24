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

from domain_service import mistake_kind, mistake_kind_label, mistake_category, mistake_tags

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
    _mcp_tool("study_today",
              "读取今天要提醒的事（给提醒/陪伴用，轻量）：待办到期/逾期、未打卡习惯、今日到期的错题与疑惑、"
              "今日/逾期学习计划、最近倒数日、今日课程与当前专注状态；含 summary 计数和 reminders 数组。"),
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
    _mcp_tool("study_todo_detail", "看一条待办详情（含全部子项/进展与是否到期）。id 或 keyword 定位。",
              {"id": _STR, "keyword": _STR}),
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
    _mcp_tool("study_todo_entry_add", "给待办加一条子项/进展。id 或 keyword 定位待办，text=内容。",
              {"id": _STR, "keyword": _STR, "text": _STR}, ["text"]),
    _mcp_tool("study_todo_entry_toggle",
              "勾选/取消待办的一条子项。id 或 keyword 定位待办，entry_id=子项 id（不填默认最后一条）。",
              {"id": _STR, "keyword": _STR, "entry_id": _STR}),
    _mcp_tool("study_todo_entry_delete",
              "删除待办的一条子项。id 或 keyword 定位待办，entry_id=子项 id（不填默认最后一条）。",
              {"id": _STR, "keyword": _STR, "entry_id": _STR}),
    _mcp_tool("study_checkin_list", "查看打卡习惯列表（连续天数/累计/今天是否已打）。"),
    _mcp_tool("study_checkin_add", "新增一个每日打卡习惯。name=名称。", {"name": _STR}, ["name"]),
    _mcp_tool("study_checkin_mark", "给打卡任务打今天的卡。id 或 keyword 二选一。",
              {"id": _STR, "keyword": _STR}),
    _mcp_tool("study_checkin_focus",
              "以某个打卡习惯开始「打卡专注模式」（正计时，绑定该习惯，跳转由界面处理）。"
              "id 或 keyword 定位打卡；结束后用 study_focus_end，再 study_focus_decide(action=done) 会顺带打今天的卡。",
              {"id": _STR, "keyword": _STR}),
    _mcp_tool("study_checkin_rename", "给打卡任务改名。id 或 keyword 定位，name=新名字。",
              {"id": _STR, "keyword": _STR, "name": _STR}, ["name"]),
    _mcp_tool("study_checkin_delete", "删除一个打卡任务（连同历史打卡记录）。", {"id": _STR}, ["id"]),
    _mcp_tool("study_mistake_list",
              "查看错题与疑惑列表（含 kind=mistake/doubt、分类 category、标签 tags、下次复习日、阶段、到期状态）。"
              "可按 kind（mistake=错题，doubt=疑惑）、subject、category、tag、q（关键词）、due=true 筛选。",
              {"kind": _STR, "subject": _STR, "category": _STR, "tag": _STR, "q": _STR, "due": _BOOL}),
    _mcp_tool("study_mistake_detail", "看一条错题/疑惑详情（完整内容、错因/卡点、分类、标签、复习进度与日期）。",
              {"id": _STR}, ["id"]),
    _mcp_tool("study_mistake_add",
              "记一条错题或疑惑。kind=mistake（默认，做错的题）/doubt（没弄懂的疑惑）；"
              "text=题目/错在哪或疑惑内容，subject=科目，why=错因/正确思路或卡点（可选），"
              "category=分类（如 概念/计算/审题/思路/公式/其他），tags=标签字符串数组（如 [\"极限\",\"易错\"]）。",
              {"text": _STR, "subject": _STR, "why": _STR, "kind": _STR,
               "category": _STR, "tags": _STR_ARR}, ["text"]),
    _mcp_tool("study_mistake_update",
              "修改一条错题/疑惑的文本、错因、科目、类型、分类或标签（保留复习进度）。id 必填；"
              "kind=mistake/doubt，category 传空串可清分类，tags 传 [] 或新数组覆盖。",
              {"id": _STR, "kind": _STR, "subject": _STR, "category": _STR,
               "tags": _STR_ARR, "text": _STR, "why": _STR}, ["id"]),
    _mcp_tool("study_mistake_review",
              "把一条错题或疑惑过一遍（按间隔进入下一档或归档）。id 从列表拿。",
              {"id": _STR}, ["id"]),
    _mcp_tool("study_mistake_delete", "删除一条错题或疑惑。", {"id": _STR}, ["id"]),
    _mcp_tool("study_focus_status", "查看当前专注状态：正在走/暂停/结束后待决定、今日与本周专注统计。"),
    _mcp_tool("study_focus_start",
              "开始一轮专注。默认倒计时：minutes=分钟数（默认25）；传 countup=true 改成正计时"
              "（从 0 开始，不暂停就一直累计，忽略 minutes）。绑定可选：不传=自由专注，"
              "传 plan_id 绑到一条学习计划（可在任务详情进入专注），传 id/keyword/text 绑待办，"
              "传 ck_id 绑打卡（界面点打卡的「专注」也走这个）；free=true 强制自由专注。",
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

# 全模块 REST 便捷写入（不用手写 {"kind":...,"op_id":...}；路径本身即操作，op_id 可省略）
REST_OPS = {
    "/api/study/review/add": "review_add",
    "/api/study/review/update": "review_update",
    "/api/study/review/done": "review_done",
    "/api/study/review/delete": "review_delete",
    "/api/study/review/stage_add": "review_stage_add",
    "/api/study/review/stage_toggle": "review_stage_toggle",
    "/api/study/review/stage_delete": "review_stage_delete",
    "/api/study/review/plan": "review_plan_ai",
    "/api/study/review/shift": "review_shift",
    "/api/study/todo/add": "todo_add",
    "/api/study/todo/update": "todo_update",
    "/api/study/todo/done": "todo_done",
    "/api/study/todo/delete": "todo_delete",
    "/api/study/todo/entry_add": "todo_entry_add",
    "/api/study/todo/entry_toggle": "todo_entry_toggle",
    "/api/study/todo/entry_delete": "todo_entry_delete",
    "/api/study/checkin/add": "checkin_add",
    "/api/study/checkin/mark": "checkin_mark",
    "/api/study/checkin/rename": "checkin_rename",
    "/api/study/checkin/delete": "checkin_delete",
    "/api/study/mistake/add": "mistake_add",
    "/api/study/mistake/update": "mistake_update",
    "/api/study/mistake/review": "mistake_review",
    "/api/study/mistake/delete": "mistake_delete",
    "/api/study/focus/start": "focus_start",
    "/api/study/focus/pause": "focus_pause",
    "/api/study/focus/resume": "focus_resume",
    "/api/study/focus/end": "focus_end",
    "/api/study/focus/cancel": "focus_cancel",
    "/api/study/focus/recall": "focus_recall",
    "/api/study/focus/result_save": "focus_result_save",
    "/api/study/focus/decide": "focus_decide",
    "/api/study/course/add": "course_add",
    "/api/study/course/update": "course_update",
    "/api/study/course/delete": "course_delete",
    "/api/study/goal/add": "goal_add",
    "/api/study/goal/update": "goal_update",
    "/api/study/goal/done": "goal_done",
    "/api/study/goal/delete": "goal_delete",
    "/api/study/daylog/add": "daylog_add",
    "/api/study/due/add": "due_add",
    "/api/study/due/update": "due_update",
    "/api/study/due/delete": "due_delete",
}

# 接口速查（GET /api/study/capabilities），给外部模型/调试用
REST_CATALOG = [
    {"method": "GET", "path": "/api/study/today", "desc": "今日提醒汇总（待办/打卡/错题/计划/倒数日/课程/专注）"},
    {"method": "GET", "path": "/api/study/state", "desc": "全部学习数据"},
    {"method": "GET", "path": "/api/study/snapshot", "desc": "MCP 同等完整快照"},
    {"method": "GET", "path": "/api/study/review", "desc": "学习计划列表（含小阶段/记录）"},
    {"method": "GET", "path": "/api/study/todos", "desc": "待办列表（含今日/逾期）"},
    {"method": "GET", "path": "/api/study/todo/detail?id=", "desc": "待办详情（全部子项）"},
    {"method": "GET", "path": "/api/study/checkins", "desc": "打卡习惯列表"},
    {"method": "GET", "path": "/api/study/mistakes", "desc": "错题与疑惑列表（?kind&subject&category&tag&q&due=1）"},
    {"method": "GET", "path": "/api/study/mistake/detail?id=", "desc": "错题/疑惑详情（完整字段与进度）"},
    {"method": "GET", "path": "/api/study/mistakes/<id>", "desc": "同上，路径传 id"},
    {"method": "GET", "path": "/api/study/focus", "desc": "专注状态与今日轮次（含成果）"},
    {"method": "GET", "path": "/api/study/courses", "desc": "课表"},
    {"method": "GET", "path": "/api/study/goals", "desc": "目标"},
    {"method": "GET", "path": "/api/study/dues", "desc": "倒数日"},
    {"method": "GET", "path": "/api/study/daylog", "desc": "学习日志（?day=YYYY-MM-DD）"},
    {"method": "GET", "path": "/api/study/capabilities", "desc": "本接口清单 + MCP 工具列表"},
    {"method": "POST", "path": "/api/study/apply", "desc": "统一幂等写入（kind + op_id）"},
    {"method": "POST", "path": "/api/study/checkin/focus", "desc": "打卡专注模式：id/keyword 开始正计时专注"},
    {"method": "POST", "path": "/api/study/upload_image", "desc": "上传专注成果图片（data URL）"},
] + [{"method": "POST", "path": p, "desc": "便捷写入 " + k, "op": k}
     for p, k in REST_OPS.items()] + [
    {"method": "POST", "path": "/mcp", "desc": "MCP JSON-RPC（tools/list、tools/call）"},
]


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
                'category': mistake_category(m.get('category')) or '未分类',
                'tags': mistake_tags(m.get('tags')),
                'text': m.get('text') or '', 'why': m.get('why') or '',
                'stage': int(m.get('stage') or 0), 'hits': int(m.get('hits') or 0),
                'next': m.get('next') or '', 'archived': bool(m.get('archived')),
                'due': bool(m.get('next') and str(m.get('next')) <= tk and not m.get('archived')),
                'at': m.get('at') or '', 'lastAt': m.get('lastAt') or '',
                'updatedAt': m.get('updatedAt') or '',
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
        """按 kind/subject/category/tag/q/due 过滤错题与疑惑（MCP 与 REST 共用）。"""
        out = list(items or [])
        args = args if isinstance(args, dict) else {}
        kind_raw = str(args.get('kind') or args.get('type') or '').strip()
        if kind_raw and kind_raw.lower() not in ('all', '全部'):
            k = mistake_kind(kind_raw)
            out = [x for x in out if mistake_kind(x.get('kind')) == k]
        subject = str(args.get('subject') or '').strip()
        if subject:
            out = [x for x in out if subject in str(x.get('subject') or '')]
        category = str(args.get('category') or args.get('mistake_category') or '').strip()
        if category and category.lower() not in ('all', '全部'):
            out = [x for x in out if (x.get('category') or '未分类') == category]
        tag = str(args.get('tag') or '').strip().lstrip('#')
        if tag and tag.lower() not in ('all', '全部'):
            out = [x for x in out if tag in (x.get('tags') or [])]
        q = str(args.get('q') or args.get('keyword') or '').strip().lower()
        if q:
            out = [x for x in out if q in ' '.join([
                str(x.get('text') or ''), str(x.get('why') or ''),
                str(x.get('subject') or ''), str(x.get('category') or ''),
                ' '.join(str(t) for t in (x.get('tags') or []))]).lower()]
        due = args.get('due')
        if due is True or str(due or '').strip().lower() in ('1', 'true', 'yes', 'on'):
            out = [x for x in out if x.get('due')]
        return out

    def mistake_detail(self, mid):
        """一条错题/疑惑的完整详情（含分类、标签、复习进度与时间）。"""
        mid = str(mid or '').strip()
        if not mid:
            return {"ok": False, "code": "E_VALIDATION", "err": "缺少 id"}
        st = self.full_state().get("state") or {}
        item = next((m for m in st.get("mistakes") or [] if str(m.get("id") or "") == mid), None)
        if item is None:
            return {"ok": False, "code": "E_NOTFOUND", "err": "没找到这条错题/疑惑"}
        return {"ok": True, "item": item}

    def todo_detail(self, query):
        """一条待办的完整详情：包含全部子项/进展、今天/逾期与时间。"""
        query = query if isinstance(query, dict) else {}
        ident = str(query.get("id") or query.get("todo_id") or "").strip()
        kw = str(query.get("keyword") or query.get("text") or "").strip()
        snap = self.dsvc.snapshot()
        rows = snap.get("todos") or []
        hit = None
        if ident:
            hit = next((t for t in rows if str(t.get("id") or "") == ident), None)
        elif kw:
            exact = [t for t in rows if str(t.get("text") or "") == kw]
            part = [t for t in rows if kw in str(t.get("text") or "")]
            if len(exact) == 1:
                hit = exact[0]
            elif len(exact) > 1 or len(part) > 1:
                return {"ok": False, "code": "E_CONFLICT",
                        "err": "有好几条待办都像「%s」，先给 id" % kw[:20]}
            elif len(part) == 1:
                hit = part[0]
        if hit is None:
            return {"ok": False, "code": "E_NOTFOUND", "err": "没找到这条待办"}
        item = dict(hit)
        raw = next((t for t in self.dsvc._list("todos")
                    if str(t.get("id") or "") == str(hit.get("id") or "")), None) or {}
        entries = raw.get("entries") if isinstance(raw.get("entries"), list) else []
        item["entries"] = [{
            "id": e.get("id"), "text": e.get("text") or "", "done": bool(e.get("done")),
            "at": e.get("at") or "", "createdAt": e.get("createdAt") or 0,
            "doneAt": e.get("doneAt") or 0,
        } for e in entries if isinstance(e, dict)]
        item["entryTotal"] = len(item["entries"])
        item["entryDone"] = sum(1 for e in item["entries"] if e["done"])
        item["today"] = str(item.get("id") or "") in set(snap.get("today") or [])
        item["overdue"] = str(item.get("id") or "") in set(snap.get("overdue") or [])
        item["doneAt"] = raw.get("doneAt") or 0
        item["focusAt"] = raw.get("focusAt") or 0
        return {"ok": True, "item": item}

    def today_overview(self):
        """今日提醒汇总：给只做提醒/陪伴的模型用的轻量接口（也供界面/AI 查询）。"""
        snap = self.dsvc.snapshot()
        st = self.full_state().get("state") or {}
        tk = str((snap.get("now") or {}).get("date") or "")
        hm = str((snap.get("now") or {}).get("hm") or "")
        today_ids = set(snap.get("today") or [])
        overdue_ids = set(snap.get("overdue") or [])
        todos_due = []
        for t in snap.get("todos") or []:
            if t.get("done"):
                continue
            tid = str(t.get("id") or "")
            if tid not in today_ids and tid not in overdue_ids:
                continue
            todos_due.append({
                "id": t.get("id"), "text": t.get("text") or "",
                "date": t.get("date") or "", "at": t.get("at") or "",
                "when": t.get("when") or "", "overdue": tid in overdue_ids,
                "entryTotal": int(t.get("entryTotal") or 0),
                "entryDone": int(t.get("entryDone") or 0),
            })
        todos_due.sort(key=lambda x: (0 if x["overdue"] else 1,
                                      x["at"] or x["date"] or "9999", str(x.get("id") or "")))
        cks = st.get("checkinTasks") or []
        ck_pending = [{
            "id": c.get("id"), "name": c.get("name") or "",
            "streak": int(c.get("streak") or 0), "total": int(c.get("total") or 0),
        } for c in cks if not c.get("done")]
        ck_done = len(cks) - len(ck_pending)
        mistakes_due = []
        for m in st.get("mistakes") or []:
            if not m.get("due") or m.get("archived"):
                continue
            mistakes_due.append({
                "id": m.get("id"), "text": m.get("text") or "",
                "kind": m.get("kind") or "mistake",
                "kindLabel": m.get("kindLabel") or mistake_kind_label(m.get("kind")),
                "subject": m.get("subject") or "未分类",
                "category": m.get("category") or "未分类",
                "tags": m.get("tags") or [], "why": m.get("why") or "",
                "next": m.get("next") or "",
            })
        rp = (snap.get("reviewPlans") or {}).get("items") or []
        reviews_due = []
        for r in rp:
            if r.get("done") or not r.get("date") or str(r.get("date")) > tk:
                continue
            stages = r.get("stages") if isinstance(r.get("stages"), list) else []
            reviews_due.append({
                "id": r.get("id"), "subject": r.get("subject") or "",
                "chapter": r.get("chapter") or "",
                "text": " · ".join([x for x in (r.get("subject"), r.get("chapter")) if x]) or "学习计划",
                "date": r.get("date") or "", "at": r.get("at") or "",
                "overdue": bool(str(r.get("date") or "") < tk),
                "note": r.get("note") or "",
                "stageDone": sum(1 for x in stages if x.get("done")),
                "stageTotal": len(stages),
            })
        reviews_due.sort(key=lambda x: (0 if x["overdue"] else 1, x["date"], x["at"] or "99:99"))
        dues_soon = sorted([d for d in (snap.get("dues") or [])
                            if 0 <= int(d.get("diff") or 0) <= 7],
                           key=lambda x: (int(x.get("diff") or 0), str(x.get("date") or "")))
        dues_overdue = [d for d in (snap.get("dues") or []) if int(d.get("diff") or 0) < 0]
        courses = snap.get("coursesToday") or []
        focus = snap.get("focus")
        reminders = []
        for x in todos_due:
            reminders.append({"type": "todo", "overdue": x["overdue"],
                              **{k: x[k] for k in ("id", "text", "date", "at", "when")}})
        for x in reviews_due:
            reminders.append({"type": "review", "overdue": x["overdue"],
                              **{k: x[k] for k in ("id", "text", "subject", "chapter", "date", "at")},
                              "stageDone": x["stageDone"], "stageTotal": x["stageTotal"]})
        for c in ck_pending:
            reminders.append({"type": "checkin", **c})
        for m in mistakes_due:
            reminders.append({"type": "mistake",
                              **{k: m[k] for k in ("id", "text", "kind", "kindLabel",
                                                   "subject", "category", "tags")}})
        for d in dues_soon:
            reminders.append({"type": "due", "id": d.get("id"), "text": d.get("name") or "",
                              "date": d.get("date") or "", "daysLeft": int(d.get("diff") or 0)})
        for c in courses:
            reminders.append({"type": "course", "text": c.get("name") or "",
                              "start": c.get("start") or "", "end": c.get("end") or ""})
        if focus:
            reminders.append({"type": "focus", "id": focus.get("id") or "",
                              "text": focus.get("todo") or "自由专注",
                              "kind": focus.get("kind") or "",
                              "at": focus.get("at") or 0})
        summary = {
            "todoDue": len(todos_due),
            "todoOverdue": sum(1 for x in todos_due if x["overdue"]),
            "reviewDue": len(reviews_due),
            "reviewOverdue": sum(1 for x in reviews_due if x["overdue"]),
            "checkinPending": len(ck_pending),
            "checkinDone": ck_done,
            "checkinTotal": len(cks),
            "mistakeDue": len(mistakes_due),
            "dueSoon": len(dues_soon),
            "dueOverdue": len(dues_overdue),
            "coursesToday": len(courses),
            "focusRunning": bool(focus),
        }
        return {"ok": True, "date": tk, "hm": hm, "summary": summary,
                "reminders": reminders,
                "todos": todos_due,
                "reviews": reviews_due,
                "checkins": {"pending": ck_pending, "done": ck_done, "total": len(cks)},
                "mistakes": mistakes_due,
                "dues": dues_soon, "duesOverdue": dues_overdue,
                "courses": courses,
                "focus": focus}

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
        if name == "study_today":
            return self.today_overview()
        if name == "study_review_list":
            rp = self.dsvc.review_plans()
            return {"ok": True, **rp}
        if name == "study_todo_list":
            snap = self.dsvc.snapshot()
            return {"ok": True, "items": snap.get("todos") or [],
                    "today": snap.get("today") or [], "overdue": snap.get("overdue") or []}
        if name == "study_todo_detail":
            return self.todo_detail(args)
        if name == "study_checkin_list":
            st = self.full_state().get("state") or {}
            return {"ok": True, "items": st.get("checkinTasks") or []}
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
            return self.mistake_detail(args.get("id"))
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
            "study_todo_entry_add": "todo_entry_add",
            "study_todo_entry_toggle": "todo_entry_toggle",
            "study_todo_entry_delete": "todo_entry_delete",
            "study_checkin_add": "checkin_add",
            "study_checkin_mark": "checkin_mark",
            "study_checkin_rename": "checkin_rename",
            "study_checkin_delete": "checkin_delete",
            "study_mistake_add": "mistake_add",
            "study_mistake_update": "mistake_update",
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
        # MCP 的 study_mistake_add/update 用 kind 区分错题/疑惑；apply 顶层的 kind 是操作名，这里改名为 item_kind
        if name in ("study_mistake_add", "study_mistake_update") and "kind" in raw:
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
        if method == "GET" and path == "/api/study/capabilities":
            return resp(200, {"ok": True, "version": PLAN_VERSION, "rest": REST_CATALOG,
                              "mcp": [{"name": t["name"], "description": t.get("description") or "",
                                       "inputSchema": t.get("inputSchema") or {}} for t in MCP_TOOLS]})
        if method == "GET" and path in ("/api/study/today", "/api/study/reminders"):
            ov = self.today_overview()
            if str(query.get("compact") or "").lower() in ("1", "true", "yes"):
                return resp(200, {"ok": True, "date": ov["date"], "hm": ov["hm"],
                                  "summary": ov["summary"], "reminders": ov["reminders"]})
            return resp(200, ov)
        if method == "GET" and path == "/api/study/state":
            return resp(200, self.full_state())
        if method == "GET" and path == "/api/study/snapshot":
            return resp(200, {"ok": True, "snapshot": self._full_snapshot()})
        if method == "GET" and path in ("/api/study/review", "/api/study/reviews"):
            return resp(200, {"ok": True, **self.dsvc.review_plans()})
        if method == "GET" and path in ("/api/study/todo/detail", "/api/study/todos/detail"):
            out = self.todo_detail(query)
            return resp(200 if out.get("ok") else 404, out)
        if method == "GET" and path in ("/api/study/todo", "/api/study/todos"):
            snap = self.dsvc.snapshot()
            return resp(200, {"ok": True, "items": snap.get("todos") or [],
                              "today": snap.get("today") or [],
                              "overdue": snap.get("overdue") or []})
        if method == "GET" and path in ("/api/study/checkin/detail", "/api/study/checkins/detail"):
            st = self.full_state().get("state") or {}
            cid = str(query.get("id") or "").strip()
            item = next((c for c in (st.get("checkinTasks") or []) if str(c.get("id") or "") == cid), None)
            if item is None:
                return resp(404, {"ok": False, "code": "E_NOTFOUND", "err": "没找到这个打卡任务"})
            return resp(200, {"ok": True, "item": item})
        if method == "GET" and path in ("/api/study/checkin", "/api/study/checkins"):
            st = self.full_state().get("state") or {}
            return resp(200, {"ok": True, "items": st.get("checkinTasks") or []})
        if method == "GET" and path in ("/api/study/mistake/detail", "/api/study/mistakes/detail"):
            out = self.mistake_detail(query.get("id"))
            return resp(200 if out.get("ok") else 404, out)
        if method == "GET" and path.startswith("/api/study/mistakes/"):
            hit = self.mistake_detail(path[len("/api/study/mistakes/"):])
            return resp(200 if hit.get("ok") else 404, hit)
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
            # `/api/study/mistake/add|update` 的 kind 自然是错题/疑惑；apply 顶层 kind 是操作名
            if kind in ("mistake_add", "mistake_update") and "kind" in raw:
                raw["item_kind"] = raw.pop("kind")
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
