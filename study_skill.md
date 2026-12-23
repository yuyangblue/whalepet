---
name: whalepet-study
description: 操作「鲸鱼娘 · 学习平台」的学习计划、待办、打卡、错题、专注、课表、目标与学习日志。当用户要查今天该复习什么、帮他排学习计划、标记完成、记错题/打卡/学习日志、批量顺延逾期计划、导入导出计划 JSON，或通过本机 MCP/接口改学习数据时使用。
---

# 鲸鱼娘 · 学习平台接入说明

学习平台与桌宠共用同一份本机 `domain.db`，所有写入都走统一幂等入口（`op_id` 去重 + 域版本防覆盖），不会重复或互相覆盖。写入落盘失败会明确返回失败（不会假成功）。

## 1. 先拿本机地址和 token

学习平台窗口的「AI 与外部接入」页会显示 `apiBase`（形如 `http://127.0.0.1:18761`）与 `token`。
所有 HTTP 请求都要带请求头 `X-Study-Token: <token>`（或查询参数 `?token=<token>`）。
只监听 `127.0.0.1`，不联网；token 可在桌宠「更多 → 学习平台」重置，重置后旧的立即失效。

## 2. 方式一：MCP（推荐，支持 MCP 的客户端直接挂）

MCP 地址：`{apiBase}/mcp`，请求头带 `X-Study-Token`。JSON-RPC 2.0，支持 `initialize` / `tools/list` / `tools/call`。
工具很多，先 `tools/list` 看完整 schema（每个参数都写了说明与必填项）。常用：

**学习计划（复习计划）**
- `study_snapshot`：读全部学习数据（复习、待办、打卡、错题、专注、课表、目标、倒数日、日志）
- `study_review_list`：只看学习计划与今日到期/逾期统计
- `study_review_add`：排一条学习计划（`subject` / `chapter` / `date` / `at` / `priority` / `note` / 可选 `stages`，`date` **必填且必须是真实存在的 YYYY-MM-DD**；`at` 可选提醒时间 `HH:MM` 或 `YYYY-MM-DDTHH:MM`；`stages` 为小阶段文字数组）
- `study_review_update`：改一条学习计划（`id` + 要改的字段；`at: ""` 可清空提醒；小阶段与记录会保留）
- `study_review_done`：标记完成/重新排上（`id`，`done`）
- `study_review_delete`：删除一条（`id`）
- `study_review_stage_add`：加一个小阶段（`id`=计划 id，`text`）
- `study_review_stage_toggle`：勾选/取消小阶段（`id`，`stage_id`，可不传 `done` 自动切换）；完成会写 `doneAt` 并记入计划 `records`
- `study_review_stage_delete`：删一个小阶段（`id`，`stage_id`）
- 计划详情数据在 `study_review_list` 的每条里：`stages=[{id,text,done,doneAt}]`、`records=[{at,type,text,...}]`（`stage_add/stage_done/stage_undo/stage_del/focus`），关联专注的时长记录也在 `records` 里
- `study_review_plan`：**批量排学习计划**，传 `items` 数组，按「科目+章节+日期+提醒时间」自动去重（同一天同一章想排两轮，给不同 `at` 即可）
- `study_review_shift`：**批量调整日期**。`days` 整数可负，默认所有未完成整体平移；`only_overdue:true` 只把逾期未完成的顺延到「今天+days」（`days:0` = 一键顺延到今天）；`ids` 限定条目；`include_done:true` 才带上已完成

**待办**：`study_todo_list` / `study_todo_add` / `study_todo_update` / `study_todo_done` / `study_todo_delete`。日期和提醒分开：只写日期 `date:"YYYY-MM-DD"`；有具体时间用 `at:"YYYY-MM-DDTHH:MM"`（`date` 留空），列表 `when` 会返回完整日期时间；改时间用 `study_todo_update`（不要删了重加），改回只写日期用 `date:"YYYY-MM-DD", clear_at:true`；`study_todo_done` 默认标完成，传 `done:false` 可把误点的恢复为未完成并保留原时间。界面排序里只写日期的排当天最前、写了具体时间的按时间排，没写日期/提醒的排最后。
**打卡**：`study_checkin_list` / `study_checkin_add` / `study_checkin_mark` / `study_checkin_rename` / `study_checkin_delete`
**错题**：`study_mistake_list` / `study_mistake_add` / `study_mistake_review` / `study_mistake_delete`
**专注**：`study_focus_status` / `study_focus_start` / `study_focus_pause` / `study_focus_resume` / `study_focus_end` / `study_focus_cancel` / `study_focus_recall` / `study_focus_decide`。带任务专注：`study_focus_start` 传 `plan_id` 绑学习计划（也可 `id/keyword/text` 绑待办或 `ck_id` 绑打卡，`free:true` 为自由专注）；传 `countup:true` 用正计时（从 0 开始，不暂停就一直累计，忽略 `minutes`），不传则按 `minutes` 倒计时。结束不用留反馈；`study_focus_end` 按实际经过秒数记 `sec`（暂停不计），关联计划时同步写进该计划的专注记录；之后用 `study_focus_decide`（`done/again/later`）收尾。
**课表**：`study_course_list` / `study_course_add` / `study_course_update` / `study_course_delete`（`course_update` / `course_delete` 支持 `id` 或 `keyword` 课程名）。课程条目含 `weeks=[生效周次]` 与 `rawWeek`（如「9-14周」「1-4周,6-8周」「第5周」「每周」）；新增/修改可传 `weeks` 数组或 `rawWeek` 文本（文本支持 `1-8周`、`1-4,6-8周`、`1-8周(单)`、`每周`，留空/不传表示每周）；`study_snapshot` / `/api/study/state` 会带 `week1`（第 1 周周一日期）、`currentWeek`（当前第几周）、`term`（学期名），据此只取某周实际生效的课程，不要把所有课程每周重复。
**目标**：`study_goal_list` / `study_goal_add` / `study_goal_update` / `study_goal_done` / `study_goal_delete`
**学习日志**：`study_daylog_list` / `study_daylog_add`（`day` 或 `date`、`study_min`、`play_min`、`topics`、`note`、`mode`）
**倒数日**：`study_due_add` / `study_due_update` / `study_due_delete`
**导入导出**：`study_export_plan` / `study_import_plan`（导入整份计划 JSON）

## 3. 方式二：REST（任何能发 HTTP 的 AI / 程序）

```
GET  {apiBase}/api/study/state       读取全部学习数据
GET  {apiBase}/api/study/review      只读学习计划（含小阶段 stages、记录 records、今日到期/逾期）
GET  {apiBase}/api/study/todos       只读待办（含今天/逾期）
GET  {apiBase}/api/study/checkins    只读打卡
GET  {apiBase}/api/study/mistakes    只读错题本
GET  {apiBase}/api/study/courses     只读课表（含 weeks/rawWeek；state 另含 week1/currentWeek/term）
GET  {apiBase}/api/study/goals       只读目标
GET  {apiBase}/api/study/dues        只读倒数日
GET  {apiBase}/api/study/daylog      只读学习日志（可加 ?day=YYYY-MM-DD 取单天）
GET  {apiBase}/api/study/focus       只读专注状态与今日统计
POST {apiBase}/api/study/apply       统一写入，body 为 {"kind":...,"op_id":..., ...参数}
POST {apiBase}/api/study/review/stage_add     给小阶段：{"id":"计划id","text":"看例题","op_id":"可选"}
POST {apiBase}/api/study/review/stage_toggle  勾选/取消小阶段：{"id":"计划id","stage_id":"小阶段id","done":true,"op_id":"可选"}
POST {apiBase}/api/study/review/stage_delete  删小阶段：{"id":"计划id","stage_id":"小阶段id","op_id":"可选"}
GET  {apiBase}/api/study/export      导出计划 JSON
POST {apiBase}/api/study/import      一键导入计划 JSON，body 为 {"plan": {...}}
POST {apiBase}/mcp                   MCP（tools/list、tools/call）
```

失败统一返回 `{"ok":false,"code":"E_...","err":"中文说明","summary":"..."}`。错误码：
`E_VALIDATION`（参数不合法）/ `E_NOTFOUND`（找不到目标）/ `E_CONFLICT`（重名或匹配到多条）/
`E_STORE`（落盘失败）/ `E_AUTH`（token 不对）/ `E_BAD_REQUEST`（请求体/缺 op_id）/
`E_NOT_MIGRATED`（内核没有这个操作）。

写入 `kind` 与参数（每个请求都要带唯一的 `op_id` 保证幂等）：
- `review_add`：`subject` / `chapter` / `date`（必填）/ `at` / `priority` / `note` / 可选 `stages`
- `review_update`：`id` + 要改的字段（`at` 传空串清除提醒；保留小阶段与记录）
- `review_done`：`id` / `done`；`review_delete`：`id`
- `review_stage_add`：`id`（计划 id）/ `text`
- `review_stage_toggle`：`id` / `stage_id` / 可选 `done`（不传即切换；完成写 `doneAt` 并记 `records`）
- `review_stage_delete`：`id` / `stage_id`
- `review_plan_ai`：`items`（批量，按 科目+章节+日期+提醒时间 去重）
- `review_shift`：`days`（必填）/ `only_overdue` / `ids` / `include_done`
- `todo_add`：`text` / `date` 或 `at`；`todo_update`：`id` 或 `keyword` + 要改的 `text`/`date`/`at`（`at:""` 或 `clear_at:true` 清具体时间，`date:""` 清日期）；`todo_done`：`id` 或 `keyword` + `done`（默认 true；`done:false` 恢复未完成并清除 `doneAt`，保留原日期/提醒）；`todo_delete`：`id` 或 `keyword`
- `todo_list` / 只读接口返回每条待办含 `date`、`at`、`done`、`doneAt`、`when`（`when` 对未来 `at` 显示完整 `YYYY-MM-DD HH:MM`）
- `checkin_add`：`name`；`checkin_mark`：`id`；`checkin_rename`：`id` 或 `keyword` + `name`；`checkin_delete`：`id`
- `mistake_add`：`subject` / `text` / `why`；`mistake_review`：`id`；`mistake_delete`：`id`
- `focus_start`：`minutes`（倒计时分钟数）或 `countup:true`（正计时，不暂停就一直累计，忽略 `minutes`）；四种绑定任选：不传=自由专注 / `plan_id`（或 `planId`/`review_id`）绑学习计划 / `id`/`keyword`/`text` 绑待办 / `ck_id` 绑打卡；`free:true` 强制自由专注（忽略计划与待办关键词）
- `focus_pause` / `focus_resume` / `focus_end`（按实际经过秒数记 `sec`，暂停不计；关联计划时同步写进计划 `records` 的专注记录）/ `focus_cancel` / `focus_recall`（旧的补/改回顾接口，关联计划时同步更新计划记录）/ `focus_decide`（`done` 时绑定待办或计划会被标完成，`again` 重开一轮，`later` 只收尾）
- `course_add`：`name` / `day`(1-7) / `start` / `end` / `place` + 可选 `rawWeek` 文本（如 `1-8周`、`1-4,6-8周`、`第5周`、`每周`）或 `weeks` 数组（如 `[1,2,3,5,6]`；不传表示每周）；`course_update`：`id` 或 `keyword` + 要改的字段（不传周次则保留原周次）；`course_delete`：`id` 或 `keyword`
- `course_list` / 只读课表返回每条课程含 `weeks`、`rawWeek`；`state` 或快照中的 `week1` 用于换算某一周实际生效课程
- `goal_add`：`title`（兼容别名 `text`）/ `why` / `steps`；`goal_update`：`id` 或 `keyword`/`title` + `add_step`/`done_step`/`status`/`why`
- `goal_done`：`id` 或 `keyword`/`title` + `done`；`goal_delete`：`id` 或 `keyword`/`title`
- `day_log`（别名 `daylog_add`）：`day`（或 `date`）/ `study_min` / `play_min` / `topics` / `note` / `mode`
- `due_add` / `due_update` / `due_delete`（`id` 或 `keyword` 定位）

## 4. 方式三：生成计划 JSON 给用户一键导入

对于不能直接访问本机的 AI（如 GPT / 豆包网页版），生成下面格式，让用户在「AI 与外部接入 → 粘贴导入计划」里贴进去即可（幂等合入）：

```json
{
  "format": "whalepet-study-plan",
  "version": 1,
  "reviewPlans": [
    {"subject": "高数", "chapter": "第三章 积分", "date": "2026-12-25", "at": "20:00", "priority": 1, "note": "重做课后题", "stages": ["看例题", "默写公式"]}
  ],
  "todos": [
    {"text": "整理本周错题", "date": "2026-12-24"}
  ]
}
```

注意字段名必须是 `reviewPlans` 与 `todos`；写错字段名或条目格式不对会返回失败并说明原因，不会假装修导成功。

## 5. 帮用户排学习计划的建议做法

1. 先调 `study_review_list` 看已有安排和到期/逾期情况，别排重复。
2. 排期时按「科目+章节+日期+提醒时间」避免撞车；一次多条用 `study_review_plan` / `review_plan_ai`。
3. 排完用一两句话告诉用户排了什么、哪天该过什么，别念工具原始结果。
4. 日期一律用 `YYYY-MM-DD` 且必须真实存在；拿不准日期时先问用户或从当天往后排。
5. 逾期太多时用 `review_shift` 的 `only_overdue:true, days:0` 一键顺延到今天，别逐条改。
6. 帮用户拆任务时，可以在 `study_review_add` 里用 `stages` 写好小阶段，或之后逐条 `study_review_stage_add`；完成一个小阶段用 `study_review_stage_toggle`（会记完成时间与 `records`）。
7. 用户说「开始专注/正计时做某任务」时：先 `study_review_list` 找到计划 id，`study_focus_start` 传 `plan_id` + `countup:true`（正计时会一直往上累计，不暂停就不停）；结束时直接 `study_focus_end`，不需要让用户写反馈；之后需要重来用 `study_focus_decide` 的 `again`，不用再 `study_focus_start`。暂停用 `study_focus_pause` / `study_focus_resume`。桌面端「专注与统计」页也会显示该任务细节、小阶段勾选与正计时。
8. 小阶段写入除 MCP 工具外，也可直接 POST `/api/study/review/stage_add|stage_toggle|stage_delete`（见上）；新建计划时可在 `review_add` / `study_review_plan` / 导入 JSON 的条目里带 `stages: ["看例题", "默写公式"]`。
9. 用户说待办时间错了/想加具体时间：用 `study_todo_update` 改 `date`/`at`（或 `clear_at:true` 回到只写日期），别删掉重加；用户误点完成说恢复某条：用 `study_todo_done` 传 `done:false`，不要新建重复待办。
10. 用户问课表为什么没课/某门课哪几周上：先读 `study_course_list` 和状态里的 `week1/currentWeek`，按 `weeks.includes(当前周)` 判断；课程本身已有 `rawWeek/weeks`，不要假设每周都上。新增/修改课程时把真实周次传给 `rawWeek` 或 `weeks`。
11. 用户要查「今天/这周实际课表」时，用 `week1` 与当天日期算出当前周，再过滤 `day` 和 `weeks`；第 1 周周一未设置时不要臆测周次，先说明并按已有字段展示。
