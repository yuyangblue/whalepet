# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习平台接口单一事实来源（single source of truth）。

每个写操作只在这里声明一次：
  kind              DomainService.apply 的 kind
  rest              REST 便捷写入路径（POST）
  mcp               MCP 工具名
  description / inputSchema  MCP 工具说明与参数
  arg_rename        MCP 参数改名（如 kind -> item_kind）
  rest_arg_rename   REST 便捷写入参数改名

研究/查询类 MCP 工具放 META_MCP_TOOLS，固定 REST 查询入口放 FIXED_REST_CATALOG。
study_hub.py 的 MCP_TOOLS / REST_OPS / REST_CATALOG、/api/study/capabilities、
mcp_call 路由与 study_skill.md 的接口目录都从这里生成，避免多处手改。
"""
from __future__ import annotations

from pathlib import Path

PLAN_VERSION = 1

# ---------- 写操作：每项只声明一次（REST / MCP / apply 共用） ----------
APPLY_OPS = [{'kind': 'review_add',
  'rest': '/api/study/review/add',
  'mcp': 'study_review_add',
  'description': '新增一条学习计划并排到某一天。subject=科目，chapter=章节/主题，date=复习日期 YYYY-MM-DD（必填），at=可选提醒时间 HH:MM 或 '
                 'YYYY-MM-DDTHH:MM，note=备注，priority=0 普通/1 重要/2 紧急，stages=可选小阶段文字数组（如 ["看例题","默写公式"]，后续可用 stage '
                 '工具打勾/删除）。',
  'inputSchema': {'type': 'object',
                  'properties': {'subject': {'type': 'string'},
                                 'chapter': {'type': 'string'},
                                 'date': {'type': 'string', 'description': 'YYYY-MM-DD，必填且必须是真实日期'},
                                 'at': {'type': 'string', 'description': '提醒时间 HH:MM 或 YYYY-MM-DDTHH:MM，可空'},
                                 'note': {'type': 'string'},
                                 'priority': {'type': 'integer'},
                                 'stages': {'type': 'array',
                                            'items': {'type': 'string'},
                                            'description': '可选：小阶段文字数组'}},
                  'required': ['date']}},
 {'kind': 'review_update',
  'rest': '/api/study/review/update',
  'mcp': 'study_review_update',
  'description': '修改一条学习计划。id 从 study_review_list 拿；可改 subject/chapter/date/note/priority/done/at（传 at="" 可清空提醒）。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'},
                                 'subject': {'type': 'string'},
                                 'chapter': {'type': 'string'},
                                 'date': {'type': 'string'},
                                 'at': {'type': 'string'},
                                 'note': {'type': 'string'},
                                 'priority': {'type': 'integer'},
                                 'done': {'type': 'boolean'}},
                  'required': ['id']}},
 {'kind': 'review_done',
  'rest': '/api/study/review/done',
  'mcp': 'study_review_done',
  'description': '把一条学习计划标记完成或重新排上。id 从 study_review_list 拿，done=true 完成 / false 取消。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'}, 'done': {'type': 'boolean'}},
                  'required': ['id']}},
 {'kind': 'review_delete',
  'rest': '/api/study/review/delete',
  'mcp': 'study_review_delete',
  'description': '删除一条学习计划。id 从 study_review_list 拿。',
  'inputSchema': {'type': 'object', 'properties': {'id': {'type': 'string'}}, 'required': ['id']}},
 {'kind': 'review_stage_add',
  'rest': '/api/study/review/stage_add',
  'mcp': 'study_review_stage_add',
  'description': '给学习计划加一个小阶段/子步骤。id=学习计划 id，text=阶段内容（如“看例题”“默写公式”）。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'}, 'text': {'type': 'string'}},
                  'required': ['id', 'text']}},
 {'kind': 'review_stage_toggle',
  'rest': '/api/study/review/stage_toggle',
  'mcp': 'study_review_stage_toggle',
  'description': '勾选/取消勾选学习计划的小阶段，完成时记录 doneAt 并写入计划记录。id=计划 id，stage_id=小阶段 id；done 不传则切换状态。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'},
                                 'stage_id': {'type': 'string'},
                                 'done': {'type': 'boolean'}},
                  'required': ['id', 'stage_id']}},
 {'kind': 'review_stage_delete',
  'rest': '/api/study/review/stage_delete',
  'mcp': 'study_review_stage_delete',
  'description': '删除学习计划里的一个小阶段。id=计划 id，stage_id=小阶段 id。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'}, 'stage_id': {'type': 'string'}},
                  'required': ['id', 'stage_id']}},
 {'kind': 'review_plan_ai',
  'rest': '/api/study/review/plan',
  'mcp': 'study_review_plan',
  'description': 'AI 帮用户批量排学习计划：items 每条 {subject, chapter, date, at?, note?, priority?, stages?}，stages 可带小阶段文字数组；按 '
                 '科目+章节+日期+at 去重（同一天同一章想排两轮，给不同 at 即可）。',
  'inputSchema': {'type': 'object',
                  'properties': {'items': {'type': 'array',
                                           'items': {'type': 'object',
                                                     'properties': {'subject': {'type': 'string'},
                                                                    'chapter': {'type': 'string'},
                                                                    'date': {'type': 'string'},
                                                                    'at': {'type': 'string'},
                                                                    'note': {'type': 'string'},
                                                                    'priority': {'type': 'integer'},
                                                                    'stages': {'type': 'array',
                                                                               'items': {'type': 'string'},
                                                                               'description': '可选：小阶段文字数组（如 '
                                                                                              '["看例题","默写公式"]）'}}}}},
                  'required': ['items']}},
 {'kind': 'review_shift',
  'rest': '/api/study/review/shift',
  'mcp': 'study_review_shift',
  'description': '批量调整学习计划日期：days 必填（整数，可负）。默认把所有未完成计划整体平移 date+days；only_overdue=true 时只顺延逾期未完成的（新日期=今天+days，days=0 '
                 '即顺延到今天）；可用 ids 限定条目，include_done=true 才包含已完成。',
  'inputSchema': {'type': 'object',
                  'properties': {'days': {'type': 'integer'},
                                 'only_overdue': {'type': 'boolean'},
                                 'ids': {'type': 'array', 'items': {'type': 'string'}},
                                 'include_done': {'type': 'boolean'}},
                  'required': ['days']}},
 {'kind': 'todo_add',
  'rest': '/api/study/todo/add',
  'mcp': 'study_todo_add',
  'description': '新增一条学习待办。text=内容，date=YYYY-MM-DD，at=YYYY-MM-DDTHH:MM。',
  'inputSchema': {'type': 'object',
                  'properties': {'text': {'type': 'string'}, 'date': {'type': 'string'}, 'at': {'type': 'string'}},
                  'required': ['text']}},
 {'kind': 'todo_update',
  'rest': '/api/study/todo/update',
  'mcp': 'study_todo_update',
  'description': '修改一条待办（按 id 或 keyword 找到）。可改 text/date/at，clear_at=true 清提醒时间。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'},
                                 'keyword': {'type': 'string'},
                                 'text': {'type': 'string'},
                                 'date': {'type': 'string'},
                                 'at': {'type': 'string'},
                                 'clear_at': {'type': 'boolean'}}}},
 {'kind': 'todo_done',
  'rest': '/api/study/todo/done',
  'mcp': 'study_todo_done',
  'description': '完成一条待办（done=false 可把误点完成的待办恢复为未完成）。id、keyword 或 text（关键词）任选其一。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'},
                                 'keyword': {'type': 'string'},
                                 'text': {'type': 'string'},
                                 'done': {'type': 'boolean'}}}},
 {'kind': 'todo_delete',
  'rest': '/api/study/todo/delete',
  'mcp': 'study_todo_delete',
  'description': '删除一条待办。id 或 keyword 二选一。',
  'inputSchema': {'type': 'object', 'properties': {'id': {'type': 'string'}, 'keyword': {'type': 'string'}}}},
 {'kind': 'todo_entry_add',
  'rest': '/api/study/todo/entry_add',
  'mcp': 'study_todo_entry_add',
  'description': '给待办加一条子项/进展。id 或 keyword 定位待办，text=内容。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'}, 'keyword': {'type': 'string'}, 'text': {'type': 'string'}},
                  'required': ['text']}},
 {'kind': 'todo_entry_toggle',
  'rest': '/api/study/todo/entry_toggle',
  'mcp': 'study_todo_entry_toggle',
  'description': '勾选/取消待办的一条子项。id 或 keyword 定位待办，entry_id=子项 id（不填默认最后一条）。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'},
                                 'keyword': {'type': 'string'},
                                 'entry_id': {'type': 'string'}}}},
 {'kind': 'todo_entry_delete',
  'rest': '/api/study/todo/entry_delete',
  'mcp': 'study_todo_entry_delete',
  'description': '删除待办的一条子项。id 或 keyword 定位待办，entry_id=子项 id（不填默认最后一条）。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'},
                                 'keyword': {'type': 'string'},
                                 'entry_id': {'type': 'string'}}}},
 {'kind': 'checkin_add',
  'rest': '/api/study/checkin/add',
  'mcp': 'study_checkin_add',
  'description': '新增一个每日打卡习惯。name=名称（必填）；detail=详情说明/打卡要求（可选，如「背 50 个新词」）；remindAt=每日提醒时间 HH:MM（可选，到点且当天未打卡时桌宠提醒，空串表示不提醒）。',
  'inputSchema': {'type': 'object',
                  'properties': {'name': {'type': 'string'},
                                 'detail': {'type': 'string'},
                                 'remindAt': {'type': 'string', 'description': 'HH:MM，如 21:30；不传或空串则不提醒'}},
                  'required': ['name']}},
 {'kind': 'checkin_mark',
  'rest': '/api/study/checkin/mark',
  'mcp': 'study_checkin_mark',
  'description': '给打卡任务打卡（默认打今天的卡）。id 或 keyword 定位任务；可选 date=YYYY-MM-DD（支持补记过去某天）、note=本次打卡详情/备注（存进该日历史记录，已打卡时再传 note 只更新详情）、done=false 取消该日打卡（默认 true）。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'},
                                 'keyword': {'type': 'string'},
                                 'date': {'type': 'string', 'description': 'YYYY-MM-DD，默认今天'},
                                 'note': {'type': 'string', 'description': '本次打卡详情或备注'},
                                 'done': {'type': 'boolean', 'description': '默认 true；传 false 取消该日打卡'}}}},
 {'kind': 'checkin_update',
  'rest': '/api/study/checkin/update',
  'mcp': 'study_checkin_update',
  'description': '修改打卡任务详情说明、每日提醒时间或名称，也可编辑某天历史打卡的详情备注。id 或 keyword 定位任务；detail=任务详情说明（空串清空）；remindAt=每日提醒时间 HH:MM（空串关闭提醒）；name=改名（可选）；另传 date（YYYY-MM-DD，默认今天）+ note=详情内容 可单独修改/补写某一天的打卡详情而不改变打卡勾选状态。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'},
                                 'keyword': {'type': 'string'},
                                 'name': {'type': 'string'},
                                 'detail': {'type': 'string'},
                                 'remindAt': {'type': 'string', 'description': 'HH:MM 或空串关闭'},
                                 'date': {'type': 'string', 'description': 'YYYY-MM-DD，配合 note 修改指定日详情'},
                                 'note': {'type': 'string', 'description': '某一天的打卡详情/备注'}}}},
 {'kind': 'checkin_rename',
  'rest': '/api/study/checkin/rename',
  'mcp': 'study_checkin_rename',
  'description': '给打卡任务改名。id 或 keyword 定位，name=新名字。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'}, 'keyword': {'type': 'string'}, 'name': {'type': 'string'}},
                  'required': ['name']}},
 {'kind': 'checkin_delete',
  'rest': '/api/study/checkin/delete',
  'mcp': 'study_checkin_delete',
  'description': '删除一个打卡任务（连同历史打卡记录）。',
  'inputSchema': {'type': 'object', 'properties': {'id': {'type': 'string'}}, 'required': ['id']}},
 {'kind': 'mistake_add',
  'rest': '/api/study/mistake/add',
  'mcp': 'study_mistake_add',
  'description': '记一条错题或疑惑。kind=mistake（默认，做错的题）/doubt（没弄懂的疑惑）；text=题目/错在哪或疑惑内容，subject=科目，why=错因/正确思路或卡点（可选），category=分类（如 '
                 '概念/计算/审题/思路/公式/其他），tags=标签字符串数组（如 ["极限","易错"]）。',
  'inputSchema': {'type': 'object',
                  'properties': {'text': {'type': 'string'},
                                 'subject': {'type': 'string'},
                                 'why': {'type': 'string'},
                                 'kind': {'type': 'string'},
                                 'category': {'type': 'string'},
                                 'tags': {'type': 'array', 'items': {'type': 'string'}}},
                  'required': ['text']},
  'arg_rename': {'kind': 'item_kind'},
  'rest_arg_rename': {'kind': 'item_kind'}},
 {'kind': 'mistake_update',
  'rest': '/api/study/mistake/update',
  'mcp': 'study_mistake_update',
  'description': '修改一条错题/疑惑的文本、错因、科目、类型、分类或标签（保留复习进度）。id 必填；kind=mistake/doubt，category 传空串可清分类，tags 传 [] 或新数组覆盖。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'},
                                 'kind': {'type': 'string'},
                                 'subject': {'type': 'string'},
                                 'category': {'type': 'string'},
                                 'tags': {'type': 'array', 'items': {'type': 'string'}},
                                 'text': {'type': 'string'},
                                 'why': {'type': 'string'}},
                  'required': ['id']},
  'arg_rename': {'kind': 'item_kind'},
  'rest_arg_rename': {'kind': 'item_kind'}},
 {'kind': 'mistake_review',
  'rest': '/api/study/mistake/review',
  'mcp': 'study_mistake_review',
  'description': '把一条错题或疑惑过一遍（按间隔进入下一档或归档）。id 从列表拿。',
  'inputSchema': {'type': 'object', 'properties': {'id': {'type': 'string'}}, 'required': ['id']}},
 {'kind': 'mistake_delete',
  'rest': '/api/study/mistake/delete',
  'mcp': 'study_mistake_delete',
  'description': '删除一条错题或疑惑。',
  'inputSchema': {'type': 'object', 'properties': {'id': {'type': 'string'}}, 'required': ['id']}},
 {'kind': 'focus_start',
  'rest': '/api/study/focus/start',
  'mcp': 'study_focus_start',
  'description': '开始一轮专注。默认倒计时：minutes=分钟数（默认25）；传 countup=true 改成正计时（从 0 开始，不暂停就一直累计，忽略 minutes）。绑定可选：不传=自由专注，传 '
                 'plan_id 绑到一条学习计划（可在任务详情进入专注），传 id/keyword/text 绑待办，传 ck_id 绑打卡（界面点打卡的「专注」也走这个）；free=true 强制自由专注。',
  'inputSchema': {'type': 'object',
                  'properties': {'minutes': {'type': 'integer'},
                                 'countup': {'type': 'boolean'},
                                 'plan_id': {'type': 'string'},
                                 'id': {'type': 'string'},
                                 'keyword': {'type': 'string'},
                                 'text': {'type': 'string'},
                                 'task': {'type': 'string'},
                                 'ck_id': {'type': 'string'},
                                 'free': {'type': 'boolean'}}}},
 {'kind': 'focus_pause',
  'rest': '/api/study/focus/pause',
  'mcp': 'study_focus_pause',
  'description': '暂停当前专注（正计时暂停期间不累计时长）。',
  'inputSchema': {'type': 'object', 'properties': {'at': {'type': 'integer'}}}},
 {'kind': 'focus_resume',
  'rest': '/api/study/focus/resume',
  'mcp': 'study_focus_resume',
  'description': '继续暂停中的专注（正计时从暂停的累计时长接着往上走）。',
  'inputSchema': {'type': 'object', 'properties': {'at': {'type': 'integer'}}}},
 {'kind': 'focus_end',
  'rest': '/api/study/focus/end',
  'mcp': 'study_focus_end',
  'description': '结束当前专注并生成一条专注记录。正计时按实际累计秒数记 sec；关联学习计划时会同时把本轮专注记录写进计划记录。',
  'inputSchema': {'type': 'object', 'properties': {'at': {'type': 'integer'}}}},
 {'kind': 'focus_cancel',
  'rest': '/api/study/focus/cancel',
  'mcp': 'study_focus_cancel',
  'description': '放弃/收起当前专注轮次（不记记录）。',
  'inputSchema': {'type': 'object', 'properties': {'at': {'type': 'integer'}}}},
 {'kind': 'focus_recall',
  'rest': '/api/study/focus/recall',
  'mcp': 'study_focus_recall',
  'description': '给某轮专注写/清空回顾。text=回顾内容，at=轮次时间戳（默认今天最后一轮），base_rev 防覆盖。',
  'inputSchema': {'type': 'object',
                  'properties': {'text': {'type': 'string'},
                                 'at': {'type': 'integer'},
                                 'base_rev': {'type': 'integer'}}}},
 {'kind': 'focus_result_save',
  'rest': '/api/study/focus/result_save',
  'mcp': 'study_focus_result_save',
  'description': '记录/修改/清空某轮专注的成果（可选）：text=文字，images=图片引用数组（/api/study/upload_image 返回的 {file,name,mime}）；text 与 '
                 'images 都为空即清空。at=轮次时间戳，省略默认当前轮或今天最后一轮。',
  'inputSchema': {'type': 'object',
                  'properties': {'at': {'type': 'integer'},
                                 'text': {'type': 'string'},
                                 'images': {'type': 'array', 'items': {'type': 'object'}}}}},
 {'kind': 'focus_decide',
  'rest': '/api/study/focus/decide',
  'mcp': 'study_focus_decide',
  'description': '对刚结束的专注做决定。action=done 完成待办 / again 再来一轮 / later 等下再说。',
  'inputSchema': {'type': 'object',
                  'properties': {'action': {'type': 'string', 'enum': ['done', 'again', 'later']},
                                 'at': {'type': 'integer'}},
                  'required': ['action']}},
 {'kind': 'course_add',
  'rest': '/api/study/course/add',
  'mcp': 'study_course_add',
  'description': '加一门课。name=课程名，day=1..7（周一到周日），start=HH:MM；可选 end/place；周次可传 weeks 数组（如 [1,2,3,4,6,7,8]）或 rawWeek '
                 "文本（如 '1-8周'、'1-4周,6-8周'、'单周'，不传=每周）。",
  'inputSchema': {'type': 'object',
                  'properties': {'name': {'type': 'string'},
                                 'day': {'type': 'integer'},
                                 'start': {'type': 'string'},
                                 'end': {'type': 'string'},
                                 'place': {'type': 'string'},
                                 'weeks': {'type': 'array', 'items': {'type': 'string'}},
                                 'rawWeek': {'type': 'string'}},
                  'required': ['name', 'day', 'start']}},
 {'kind': 'course_update',
  'rest': '/api/study/course/update',
  'mcp': 'study_course_update',
  'description': '改课表条目（按 id 或 keyword 定位课程名）。可改 name/day/start/end/place/weeks/rawWeek。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'},
                                 'keyword': {'type': 'string'},
                                 'name': {'type': 'string'},
                                 'day': {'type': 'integer'},
                                 'start': {'type': 'string'},
                                 'end': {'type': 'string'},
                                 'place': {'type': 'string'},
                                 'weeks': {'type': 'array', 'items': {'type': 'string'}},
                                 'rawWeek': {'type': 'string'}}}},
 {'kind': 'course_delete',
  'rest': '/api/study/course/delete',
  'mcp': 'study_course_delete',
  'description': '删掉课表里的一门课。id 或 keyword（课程名）二选一。',
  'inputSchema': {'type': 'object', 'properties': {'id': {'type': 'string'}, 'keyword': {'type': 'string'}}}},
 {'kind': 'goal_add',
  'rest': '/api/study/goal/add',
  'mcp': 'study_goal_add',
  'description': '新增一个目标。title（兼容别名 text）=目标名，why=原因，steps=步骤文本数组。',
  'inputSchema': {'type': 'object',
                  'properties': {'title': {'type': 'string'},
                                 'text': {'type': 'string'},
                                 'why': {'type': 'string'},
                                 'steps': {'type': 'array', 'items': {'type': 'string'}}}}},
 {'kind': 'goal_update',
  'rest': '/api/study/goal/update',
  'mcp': 'study_goal_update',
  'description': '更新目标（按 id 或 keyword/title 定位）。可 add_step=加一步，done_step=划掉匹配的一步，status=active/paused/done，why=更新原因。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'},
                                 'keyword': {'type': 'string'},
                                 'title': {'type': 'string'},
                                 'add_step': {'type': 'string'},
                                 'done_step': {'type': 'string'},
                                 'status': {'type': 'string'},
                                 'why': {'type': 'string'}}}},
 {'kind': 'goal_done',
  'rest': '/api/study/goal/done',
  'mcp': 'study_goal_done',
  'description': '把目标标成完成（done=false 重新开始）。id 或 keyword 定位。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'},
                                 'keyword': {'type': 'string'},
                                 'title': {'type': 'string'},
                                 'done': {'type': 'boolean'}}}},
 {'kind': 'goal_delete',
  'rest': '/api/study/goal/delete',
  'mcp': 'study_goal_delete',
  'description': '删除一个目标。id 或 keyword 定位。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'},
                                 'keyword': {'type': 'string'},
                                 'title': {'type': 'string'}}}},
 {'kind': 'daylog_add',
  'rest': '/api/study/daylog/add',
  'mcp': 'study_daylog_add',
  'description': '记/改一条每日学习日志。day=YYYY-MM-DD（默认今天，兼容 date），study_min/play_min=分钟，topics=学了什么数组，note=备注，mode=add '
                 '累加（默认）/set 覆盖。',
  'inputSchema': {'type': 'object',
                  'properties': {'day': {'type': 'string'},
                                 'date': {'type': 'string'},
                                 'study_min': {'type': 'integer'},
                                 'play_min': {'type': 'integer'},
                                 'topics': {'type': 'array', 'items': {'type': 'string'}},
                                 'note': {'type': 'string'},
                                 'mode': {'type': 'string'}}}},
 {'kind': 'due_add',
  'rest': '/api/study/due/add',
  'mcp': 'study_due_add',
  'description': '加一个倒数日。name=事件名，date=YYYY-MM-DD。',
  'inputSchema': {'type': 'object',
                  'properties': {'name': {'type': 'string'}, 'date': {'type': 'string'}},
                  'required': ['name', 'date']}},
 {'kind': 'due_update',
  'rest': '/api/study/due/update',
  'mcp': 'study_due_update',
  'description': '改倒数日（keyword 或 id 定位，可改 name/date）。',
  'inputSchema': {'type': 'object',
                  'properties': {'id': {'type': 'string'},
                                 'keyword': {'type': 'string'},
                                 'name': {'type': 'string'},
                                 'date': {'type': 'string'}}}},
 {'kind': 'due_delete',
  'rest': '/api/study/due/delete',
  'mcp': 'study_due_delete',
  'description': '删一个倒数日（keyword 或 id 定位）。',
  'inputSchema': {'type': 'object', 'properties': {'id': {'type': 'string'}, 'keyword': {'type': 'string'}}}}]

# ---------- 只读/特殊 MCP 工具（不直接是某个 apply kind） ----------
META_MCP_TOOLS = [{'name': 'study_snapshot',
  'description': '读取完整学习快照：复习计划、待办、打卡、错题与疑惑、专注、课表、目标、倒数日、学习日志与今日/逾期统计。',
  'inputSchema': {'type': 'object', 'properties': {}}},
 {'name': 'study_today',
  'description': '读取今天要提醒的事项（轻量，用户只问今日安排时调用）：待办到期/逾期、未打卡习惯、今日到期的错题与疑惑、今日/逾期学习计划、最近倒数日、今日课程与当前专注状态；含 summary 计数和 reminders '
                 '数组。',
  'inputSchema': {'type': 'object', 'properties': {}}},
 {'name': 'study_review_list',
  'description': '只看学习计划列表（科目/章节/日期/提醒/完成状态/小阶段 stages 与完成数/记录 records/今日到期与逾期数）。',
  'inputSchema': {'type': 'object', 'properties': {}}},
 {'name': 'study_todo_list', 'description': '看待办列表与今日/逾期统计。', 'inputSchema': {'type': 'object', 'properties': {}}},
 {'name': 'study_todo_detail',
  'description': '看一条待办详情（含全部子项/进展与是否到期）。id 或 keyword 定位。',
  'inputSchema': {'type': 'object', 'properties': {'id': {'type': 'string'}, 'keyword': {'type': 'string'}}}},
 {'name': 'study_checkin_list',
  'description': '查看打卡习惯列表（含连续天数/累计/今天是否已打，以及任务详情 detail、每日提醒时间 remindAt、历史打卡详情 notes）。',
  'inputSchema': {'type': 'object', 'properties': {}}},
 {'name': 'study_checkin_detail',
  'description': '查看单个打卡任务的完整详情：detail（打卡要求/说明）、remindAt（每日提醒时间）、streak/total、days 与 notes（每天打卡的时间、专注时长 focusSec、详情备注 text）。id 或 keyword 定位。',
  'inputSchema': {'type': 'object', 'properties': {'id': {'type': 'string'}, 'keyword': {'type': 'string'}}}},
 {'name': 'study_checkin_focus',
  'description': '以某个打卡习惯开始「打卡专注模式」（正计时，绑定该习惯，跳转由界面处理）。id 或 keyword 定位打卡；结束后用 study_focus_end，再 '
                 'study_focus_decide(action=done) 会顺带打今天的卡，并把本轮专注时长与反馈写进当天打卡详情 notes。',
  'inputSchema': {'type': 'object', 'properties': {'id': {'type': 'string'}, 'keyword': {'type': 'string'}}}},
 {'name': 'study_mistake_list',
  'description': '查看错题与疑惑列表（含 kind=mistake/doubt、分类 category、标签 tags、下次复习日、阶段、到期状态）。可按 '
                 'kind（mistake=错题，doubt=疑惑）、subject、category、tag、q（关键词）、due=true 筛选。',
  'inputSchema': {'type': 'object',
                  'properties': {'kind': {'type': 'string'},
                                 'subject': {'type': 'string'},
                                 'category': {'type': 'string'},
                                 'tag': {'type': 'string'},
                                 'q': {'type': 'string'},
                                 'due': {'type': 'boolean'}}}},
 {'name': 'study_mistake_detail',
  'description': '看一条错题/疑惑详情（完整内容、错因/卡点、分类、标签、复习进度与日期）。',
  'inputSchema': {'type': 'object', 'properties': {'id': {'type': 'string'}}, 'required': ['id']}},
 {'name': 'study_focus_status',
  'description': '查看当前专注状态：正在走/暂停/结束后待决定、今日与本周专注统计。',
  'inputSchema': {'type': 'object', 'properties': {}}},
 {'name': 'study_course_list',
  'description': '查看课表（按星期/节次，含 weeks/rawWeek 周次；按第 1 周 week1 换算当前周）。',
  'inputSchema': {'type': 'object', 'properties': {}}},
 {'name': 'study_goal_list',
  'description': '查看目标列表（含步骤、完成进度与状态）。',
  'inputSchema': {'type': 'object', 'properties': {}}},
 {'name': 'study_daylog_list', 'description': '查看每日学习日志（按日期）。', 'inputSchema': {'type': 'object', 'properties': {}}},
 {'name': 'study_export_plan',
  'description': '导出整份学习计划 JSON（复习计划+待办）。',
  'inputSchema': {'type': 'object', 'properties': {}}},
 {'name': 'study_import_plan',
  'description': '导入一份学习平台导出的计划 JSON（plan 字段是导出文件格式），幂等合入复习计划与待办。',
  'inputSchema': {'type': 'object', 'properties': {'plan': {'type': 'object'}}, 'required': ['plan']}}]

# ---------- 固定 REST 清单（查询、上传、apply、MCP 入口） ----------
FIXED_REST_CATALOG = [{'method': 'GET', 'path': '/api/study/today', 'desc': '今日提醒汇总（待办/打卡/错题/计划/倒数日/课程/专注）'},
 {'method': 'GET', 'path': '/api/study/state', 'desc': '全部学习数据'},
 {'method': 'GET', 'path': '/api/study/snapshot', 'desc': 'MCP 同等完整快照'},
 {'method': 'GET', 'path': '/api/study/review', 'desc': '学习计划列表（含小阶段/记录）'},
 {'method': 'GET', 'path': '/api/study/todos', 'desc': '待办列表（含今日/逾期）'},
 {'method': 'GET', 'path': '/api/study/todo/detail?id=', 'desc': '待办详情（全部子项）'},
 {'method': 'GET', 'path': '/api/study/checkins', 'desc': '打卡习惯列表（含 detail、remindAt、notes 历史详情）'},
 {'method': 'GET', 'path': '/api/study/checkin/detail?id=（或 keyword=）', 'desc': '单个打卡任务的完整详情与历史打卡记录'},
 {'method': 'GET', 'path': '/api/study/mistakes', 'desc': '错题与疑惑列表（?kind&subject&category&tag&q&due=1）'},
 {'method': 'GET', 'path': '/api/study/mistake/detail?id=', 'desc': '错题/疑惑详情（完整字段与进度）'},
 {'method': 'GET', 'path': '/api/study/mistakes/<id>', 'desc': '同上，路径传 id'},
 {'method': 'GET', 'path': '/api/study/focus', 'desc': '专注状态与今日轮次（含成果）'},
 {'method': 'GET', 'path': '/api/study/courses', 'desc': '课表'},
 {'method': 'GET', 'path': '/api/study/goals', 'desc': '目标'},
 {'method': 'GET', 'path': '/api/study/dues', 'desc': '倒数日'},
 {'method': 'GET', 'path': '/api/study/daylog', 'desc': '学习日志（?day=YYYY-MM-DD）'},
 {'method': 'GET', 'path': '/api/study/capabilities', 'desc': '本接口清单 + MCP 工具列表'},
 {'method': 'POST', 'path': '/api/study/apply', 'desc': '统一幂等写入（kind + op_id）'},
 {'method': 'POST', 'path': '/api/study/checkin/focus', 'desc': '打卡专注模式：id/keyword 开始正计时专注'},
 {'method': 'POST', 'path': '/api/study/upload_image', 'desc': '上传专注成果图片（data URL）'}]

# ---------- 由上面的单一声明派生出的索引与清单 ----------
MCP_TOOLS = [{'name': s['mcp'], 'description': s['description'], 'inputSchema': s['inputSchema']}
             for s in APPLY_OPS] + [{'name': t['name'], 'description': t['description'],
                                     'inputSchema': t['inputSchema']} for t in META_MCP_TOOLS]

# 保持原 MCP 工具顺序（按名称索引即可，顺序不影响协议；方便与旧版本比对）
MCP_TOOL_NAMES = {t['name'] for t in MCP_TOOLS}
MCP_TOOL_BY_NAME = {t['name']: t for t in MCP_TOOLS}

REST_OPS = {s['rest']: s['kind'] for s in APPLY_OPS}
REST_SPEC_BY_KIND = {s['kind']: s for s in APPLY_OPS}
MCP_APPLY_SPEC_BY_NAME = {s['mcp']: s for s in APPLY_OPS}

REST_CATALOG = list(FIXED_REST_CATALOG) + [
    {'method': 'POST', 'path': s['rest'], 'desc': '便捷写入 ' + s['kind'], 'op': s['kind']}
    for s in APPLY_OPS
] + [
    {'method': 'POST', 'path': '/mcp', 'desc': 'MCP JSON-RPC（tools/list、tools/call）'},
]


def validate_registry():
    """启动/测试时自检：kind / REST / MCP 唯一，说明与 schema 完整。"""
    seen = set()
    for s in APPLY_OPS:
        for field in ('kind', 'rest', 'mcp', 'description', 'inputSchema'):
            if not s.get(field):
                raise ValueError('APPLY_OPS 缺字段 %s: %r' % (field, s.get('kind')))
        for key in (s['kind'], s['rest'], s['mcp']):
            if key in seen:
                raise ValueError('接口声明重复：%s' % key)
            seen.add(key)
        if s['inputSchema'].get('type') != 'object':
            raise ValueError('MCP schema 必须是 object：%s' % s['mcp'])
    for t in META_MCP_TOOLS:
        if t['name'] in seen:
            raise ValueError('MCP 工具名重复：%s' % t['name'])
        if not t.get('description') or not t.get('inputSchema'):
            raise ValueError('META MCP 工具缺说明/schema：%s' % t['name'])
        seen.add(t['name'])
    return True


def render_skill_catalog():
    """生成 study_skill.md 末尾的接口目录；文档与注册表用 validate_skill_catalog 校验同步。"""
    lines = ['## 7. 接口目录（由 study_registry.py 自动生成，勿手改）', '', '### MCP 工具', '']
    for t in MCP_TOOLS:
        desc = str(t.get('description') or '').replace('\n', ' ').strip()
        lines.append('- `%s`：%s' % (t['name'], desc))
    lines += ['', '### REST 便捷写入', '']
    for s in APPLY_OPS:
        lines.append('- `POST %s` → `%s`' % (s['rest'], s['kind']))
    lines.append('')
    return '\n'.join(lines)


def validate_skill_catalog(text):
    """检查 study_skill.md 是否与注册表生成的目录一致。"""
    expected = render_skill_catalog()
    if expected not in (text or ''):
        raise ValueError('study_skill.md 的接口目录未与 study_registry.py 同步，请重新生成')
    return True


def sync_skill_catalog(skill_path):
    """把生成的接口目录写回 study_skill.md（保留前面手写说明）。"""
    p = Path(skill_path)
    text = p.read_text(encoding='utf-8')
    marker = '## 7. 接口目录（由 study_registry.py 自动生成，勿手改）'
    head = text.split(marker, 1)[0].rstrip() + '\n\n'
    p.write_text(head + render_skill_catalog(), encoding='utf-8')
    return p


validate_registry()
