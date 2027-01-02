---
name: whalepet-study
description: 操作「糯米」桌面宠物的学习平台（本机 HTTP + MCP）：学习计划与小阶段、待办与子项、打卡（含详情说明、每日提醒时间、按计划步骤打卡与提前订计划、历史打卡详情记录、打卡专注模式）、错题与疑惑（分类/标签/详情/编辑）、专注计时与专注成果（可选文字+图片，图片可拖入）、课表、目标、学习日志、倒数日、今日提醒汇总。当用户要查今天提醒什么、记待办/错题/疑惑/打卡/日志、设打卡提醒或查历史打卡详情、给打卡订计划/按步骤打卡、开始专注或打卡专注、记录或修改专注成果、查详情、顺延逾期计划、导入导出计划 JSON 时使用。
version: 1.7
applies_to: 糯米 v266 及以上
---
# 糯米 · 学习平台（可移植版）

给任何能发 HTTP 或挂 MCP 的 AI 用。学习平台是「糯米」桌面宠物内置的本地服务，和桌宠共用一份 `domain.db`；所有写入走统一幂等入口（`op_id` 去重 + 域版本防覆盖），不会重复写、也不会互相覆盖。写入失败会明确报错，不会假成功。

## 0. 安装（三步）

**前置**：用户电脑上装了「糯米」并正在运行，且在学习平台里打开了「AI 与外部接入」。

**第一步：拿到地址和 token**
让用户打开桌宠 →「更多 → 学习平台 → AI 与外部接入」，页面上有两个值：

- `apiBase`，通常 `http://127.0.0.1:18761`
- `token`，一串 32 位十六进制

服务只监听 `127.0.0.1`，不联网。token 可以在同一页重置，重置后旧值立即失效。

> Windows 上如果用户找不到 token 文件位置，可读 `%APPDATA%\whalepet\study_token.json` 的 `token` 字段（可选技巧，不保证所有版本都有）。

**第二步：选一种接入方式**

- **方式 A：MCP**（客户端支持 MCP 时最省事）

  ```json
  {
    "mcpServers": {
      "whalepet-study": {
        "type": "http",
        "url": "http://127.0.0.1:18761/mcp",
        "headers": { "X-Study-Token": "<token>" }
      }
    }
  }
  ```

  只支持 stdio 的客户端（如 Claude Desktop）改用：

  ```json
  {
    "mcpServers": {
      "whalepet-study": {
        "command": "npx",
        "args": ["-y", "mcp-remote", "http://127.0.0.1:18761/mcp",
                 "--header", "X-Study-Token:<token>"]
      }
    }
  }
  ```

  挂上后先 `tools/list`，一切以实际返回为准（不同版本工具多少不同）。
- **方式 B：直接发 HTTP**（任何语言都行）

  ```bash
  curl -s http://127.0.0.1:18761/api/study/state -H "X-Study-Token: <token>"
  curl -s http://127.0.0.1:18761/api/study/today -H "X-Study-Token: <token>"
  ```
- **方式 C：完全没有本机访问权限**（网页版 AI、远程模型）

  不要猜接口，直接生成计划 JSON 让用户粘贴导入，见第 5 节。

**第三步：自检**

调一次 `GET /api/study/state`，应当返回 `{"ok":true,"state":{...}}`。逐项确认：

- 有 `now.date`，说明服务活着
- 有 `courses`，说明数据读到了
- 再调 `tools/list`（走 MCP 时）确认工具数量

自检不通过按下表定位：

| 现象                 | 原因                             |
| -------------------- | -------------------------------- |
| 连接被拒绝 / 空响应  | 桌宠没运行，或被用户关掉了       |
| `401 Unauthorized` | 缺 token 或 token 过期，重新取   |
| `E_AUTH`           | token 不对                       |
| 404                  | 该端点在这个版本不存在，换等价的 |

## 1. 能力边界（先读这段，少踩坑）

- **按用户请求操作**：用户问今天有什么/要提醒什么时，先调 `study_today`（或 `GET /api/study/today`）拿今天的待办、未打卡、到期错题/疑惑、计划、倒数日、课程与专注状态，直接回答；用户明确要求「帮我排计划/拆阶段」时再走学习计划接口，按第 6 节规则排。未确认前不要批量改写或删除已有数据。
- **接口齐全**：所有功能都有 REST 便捷路径和 MCP 工具；`GET /api/study/capabilities` 返回全部 REST 路径与 MCP 工具说明；写操作也可统一走 `POST /api/study/apply`（带 `op_id`）。
- 一条**学习计划**（review）= 一个任务 = 某科目某章节的某一天。它下面可以挂**小阶段**（stages），逐项勾选，平台显示 `stageDone/stageTotal`。
- 小阶段**没有自己的日期**。跨天的阶段（今天学、明天复习）必须各占一条计划。
- 一条计划只有一个 `date`，`at` 只是提醒时间。
- 计划完成和小阶段勾完是两件事，全部阶段勾完不会自动完成计划。

## 2. MCP（推荐）

地址 `{apiBase}/mcp`，请求头带 `X-Study-Token`。JSON-RPC 2.0，支持 `initialize` / `tools/list` / `tools/call`。

**今日事项（轻量查询，只查看今天时用这个）**

- `study_today`：无参数，返回 `date` / `hm` / `summary` 计数与 `reminders` 提醒列表，以及 `todos`（今天到期+逾期）、`reviews`（今天到期/逾期计划）、`checkins.pending`、`mistakes`（今天到期错题/疑惑，含 kind/category/tags）、`dues`（7 天内）、`courses`、`focus`。只提醒时读它即可，不必拉完整快照。

**学习计划**

- `study_snapshot`：读全部学习数据
- `study_review_list`：只看计划与今日到期/逾期
- `study_review_add`：排一条（`subject` / `chapter` / `date` 必填且必须是真实 `YYYY-MM-DD` / `at` 提醒 `HH:MM` 或 `YYYY-MM-DDTHH:MM` / `priority` / `note` / 可选 `stages` 文字数组）
- `study_review_update`：改一条（`id` + 字段；`at:""` 清提醒；小阶段与记录保留）
- `study_review_done`：完成/重排（`id`，`done`）
- `study_review_delete`：删除（`id`）
- `study_review_stage_add`：加小阶段（`id`，`text`）
- `study_review_stage_toggle`：勾/取消（`id`，`stage_id`，`done` 可不传自动切换）
- `study_review_stage_delete`：删小阶段（`id`，`stage_id`）
- `study_review_plan`：批量排，`items` 数组，按「科目+章节+日期+提醒时间」去重（同一天同一章想排两轮就给不同 `at`）
- `study_review_shift`：批量改期。`days` 可负；默认平移所有未完成；`only_overdue:true` 把逾期未完成顺延到「今天+days」（`days:0` 即顺延到今天）；`ids` 限定；`include_done` 才带已完成

每条计划会带 `stages=[{id,text,done,doneAt}]` 与 `records=[{at,type,text,...}]`（`stage_add` / `stage_done` / `stage_undo` / `stage_del` / `focus`），关联专注的时长也在 `records` 里。

**待办**：`study_todo_list` / `study_todo_detail`（`id` 或 `keyword`，含全部子项与今天/逾期）/ `study_todo_add` / `study_todo_update` / `study_todo_done` / `study_todo_delete`；子项：`study_todo_entry_add`（`id`/`keyword` + `text`）/ `study_todo_entry_toggle`（+ `entry_id`，不传默认最后一条）/ `study_todo_entry_delete`（+ `entry_id`）。
只写日期用 `date:"YYYY-MM-DD"`；有具体时间用 `at:"YYYY-MM-DDTHH:MM"`（`date` 留空），列表 `when` 返回完整时间。时间改错用 `study_todo_update`，别删了重加；改回只写日期用 `date:"YYYY-MM-DD", clear_at:true`；误点完成用 `study_todo_done` 传 `done:false`。界面排序：只写日期的排当天最前，有具体时间按时排，都没写的排最后。

**打卡**：`study_checkin_list` / `study_checkin_detail`（`id` 或 `keyword`，返回完整详情说明、提醒时间、打卡日期 `days` 与按日期保存的历史详情 `notes`）/ `study_checkin_add`（`name`，可选 `detail` 详情说明、`remindAt` 每日提醒 `'HH:MM'`）/ `study_checkin_mark`（`id`/`keyword` + 可选 `note` 本次打卡详情、`date` 补记某天、`done:false` 取消打卡；取消打卡保留详情记录）/ `study_checkin_update`（`id`/`keyword` 改 `name`/`detail`/`remindAt`（空串关提醒）；传 `date`+`note` 单独改/补某天的打卡详情而不改变打卡勾选状态）/ `study_checkin_rename` / `study_checkin_delete` / `study_checkin_focus` / `study_checkin_plan`（提前给打卡订/改有序步骤计划，`plan` 传步骤文字数组，最多 30 步，传 `[]` 清空）/ `study_checkin_step`（按计划打卡：勾选/取消某天的某个步骤，`step_id` 或 `step_index` 定位，`done:false` 取消，全部步骤勾完自动算当天已打卡，没勾完则不打卡；`checkin_mark` 直接打卡等于把当天全部步骤勾完，取消打卡会同时清掉步骤进度）
`study_checkin_focus`（`id` 或 `keyword`）开始「打卡专注模式」：正计时、绑定这个打卡习惯；结束后 `study_focus_end`（可带 `feedback` 反馈）再 `study_focus_decide(action="done")` 会给今天打卡（已打过也不重复加天，但会把本轮专注秒数 `focusSec` 和 `feedback` 写进当天 `notes`）；`action="later"` 则只记专注时长不打卡。界面「详情」弹窗可改习惯详情、提醒时间、写今日打卡详情、补卡、查看/修改每一天的历史打卡详情，也可直接「进入专注」。

**错题与疑惑**：`study_mistake_list` / `study_mistake_detail`（`id`）/ `study_mistake_add`（`subject` / `text` / `why` / `kind` / `category` / `tags`）/ `study_mistake_update`（`id` + 要改的字段，保留复习进度）/ `study_mistake_review` / `study_mistake_delete`
`kind` 区分两类：`mistake`（做错的题，默认）或 `doubt`（没弄懂的疑惑）。两类共用同一本，按 1/3/7/15/30 天间隔复习；`category` 是分类（单选，如 概念/计算/审题/思路/公式/记忆/其他，可自定义，空=未分类），`tags` 是标签数组（最多 8 个、每个 ≤12 字，如 `["极限","易错"]`）；`text`/`why` 支持 Markdown（粗体、斜体、行内代码、列表、代码块）。
`study_mistake_list` 可按 `kind`、`subject`、`category`、`tag`、`q`（关键词）、`due:true` 筛选，返回每条 `kind`/`kindLabel`/`category`/`tags` 和 `counts`（各类数量）；`study_mistake_detail` 返回完整字段与进度（`stage/hits/at/lastAt/updatedAt`）。老数据没有 `kind` 一律按错题、没有分类按「未分类」、没有标签按 `[]`。界面点条目可看详情/编辑/过一遍/删；支持按类型、科目、分类、标签筛选。

**专注**：`study_focus_status` / `start` / `pause` / `resume` / `end` / `cancel` / `recall` / `result_save` / `decide`
`start` 传 `plan_id` 绑学习计划（或 `id`/`keyword`/`text` 绑待办、`ck_id` 绑打卡、`free:true` 自由专注）；`countup:true` 正计时（忽略 `minutes`）。`end` 按实际经过秒数记 `sec`（暂停不计），关联计划时同步写进该计划 `records`。收尾用 `study_focus_decide`（`done`/`again`/`later`）。
`study_focus_result_save` 给某轮专注记「成果」：`text` 文字（≤1000 字）、`images` 图片引用数组（先 `POST /api/study/upload_image` 上传，返回 `{file,name,mime}`；最多 6 张），两者都可选，都为空表示清空；界面支持点选或直接把图片拖进「记录成果」区域；`at` 是轮次时间戳（省略=当前轮/今天最后一轮）。成果随 `focus_end` 自动进专注记录、今日 `focusRounds[].result` 与关联计划 `records[].result`；结束后也可继续改/清。

**课表**：`study_course_list` / `add` / `update` / `delete`（后两个支持 `id` 或 `keyword` 课程名）。条目含 `weeks=[生效周次]` 与 `rawWeek`（如「9-14周」「1-4周,6-8周」「第5周」「每周」）。快照里带 `week1`（第 1 周周一）、`currentWeek`、`term`，用它判断当前周实际生效课程，不要把课程每周重复。

**目标**：`study_goal_list` / `add`（`title`，兼容 `text`）/ `update`（`add_step`/`done_step`/`status`/`why`）/ `done` / `delete`

**学习日志**：`study_daylog_list` / `study_daylog_add`（`day` 或 `date`、`study_min`、`play_min`、`topics`、`note`、`mode`）

**倒数日**：`study_due_add` / `update` / `delete`

**导入导出**：`study_export_plan` / `study_import_plan`

## 3. REST

```
GET  {apiBase}/api/study/capabilities 全部 REST 路径 + MCP 工具说明（接口清单）
GET  {apiBase}/api/study/today        今日提醒汇总（?compact=1 只要 summary+reminders；/api/study/reminders 同）
GET  {apiBase}/api/study/state        全部数据
GET  {apiBase}/api/study/review       只读计划（含 stages、records、今日到期/逾期）
GET  {apiBase}/api/study/todos        只读待办
GET  {apiBase}/api/study/todo/detail?id=  待办详情（全部子项/进展、今天/逾期）
GET  {apiBase}/api/study/checkins     只读打卡列表（含 detail / remindAt / notes；?id= 看单个详情）
GET  {apiBase}/api/study/checkin/detail?id=  打卡详情（?keyword=习惯名 也可；含每日打卡详情 notes）
GET  {apiBase}/api/study/mistakes     错题与疑惑（?kind=mistake|doubt&subject=&category=&tag=&q=&due=1）
GET  {apiBase}/api/study/mistake/detail?id=  错题/疑惑详情；/api/study/mistakes/<id> 同
GET  {apiBase}/api/study/courses      只读课表
GET  {apiBase}/api/study/goals        只读目标
GET  {apiBase}/api/study/dues         只读倒数日
GET  {apiBase}/api/study/daylog       只读日志（可 ?day=YYYY-MM-DD）
GET  {apiBase}/api/study/focus        只读专注状态（含 focusRounds[].result）
POST {apiBase}/api/study/apply        统一写入 {"kind":...,"op_id":..., ...参数}
POST {apiBase}/api/study/upload_image 上传专注成果图片 {"name":"图名","data":"data:image/jpeg;base64,..."}（≤6MB，支持 jpg/png/webp/gif）
GET  {apiBase}/api/study/media/focus/<文件名>?token=...   读取已上传的成果图片
```

**各模块 REST 便捷写入**（路径即操作，`op_id` 可省略；请求体是 JSON 参数对象，会返回和 `apply` 一样的 `{ok,summary,data,sync}`，完整清单见 `capabilities`）：

```
POST /api/study/review/add|update|done|delete|plan|shift
POST /api/study/review/stage_add|stage_toggle|stage_delete
POST /api/study/todo/add|update|done|delete
POST /api/study/todo/entry_add|entry_toggle|entry_delete
POST /api/study/checkin/add|mark|update|rename|delete|focus
POST /api/study/mistake/add|update|review|delete
POST /api/study/focus/start|pause|resume|end|cancel|recall|result_save|decide
POST /api/study/course/add|update|delete
POST /api/study/goal/add|update|done|delete
POST /api/study/daylog/add
POST /api/study/due/add|update|delete
GET  /api/study/export       导出计划 JSON
POST /api/study/import       导入 {"plan": {...}}
POST /mcp                    MCP 入口
```

便捷路径里 `mistake/add|update` 可以直接用 `"kind":"mistake"|"doubt"`（路由会自动转 `item_kind`）；`/api/study/apply` 顶层 `kind` 是操作名，所以写 `"item_kind"`。`checkin/focus` 传 `{"id":"打卡id"}` 或 `{"keyword":"习惯名"}` 即可开始正计时打卡专注。

失败统一返回 `{"ok":false,"code":"E_...","err":"中文说明","summary":"..."}`：

`E_VALIDATION` 参数不合法 / `E_NOTFOUND` 找不到目标 / `E_CONFLICT` 重名或匹配多条 / `E_STORE` 落盘失败 / `E_AUTH` token 不对 / `E_BAD_REQUEST` 请求体或 `op_id` 缺失 / `E_NOT_MIGRATED` 内核没有这个操作。

写入 `kind`（每个请求必须带唯一 `op_id`）：

- `review_add`：`subject` / `chapter` / `date`（必填）/ `at` / `priority` / `note` / 可选 `stages`
- `review_update`：`id` + 字段（`at:""` 清提醒，保留小阶段与记录）
- `review_done`：`id` / `done`；`review_delete`：`id`
- `review_stage_add` / `review_stage_toggle` / `review_stage_delete`（字段同上）
- `review_plan_ai`：`items`（批量去重）
- `review_shift`：`days` / `only_overdue` / `ids` / `include_done`
- `todo_add`：`text` + `date` 或 `at`；`todo_update`：`id`/`keyword` + 字段（`at:""` 或 `clear_at:true` 清时间，`date:""` 清日期）；`todo_done`：`id`/`keyword` + `done`；`todo_delete`；`todo_entry_add`：`id`/`keyword` + `text`；`todo_entry_toggle` / `todo_entry_delete`：`id`/`keyword` + `entry_id`（可省略=最后一条）
- `checkin_add`：`name` + 可选 `detail`/`desc`、`remindAt`（`'HH:MM'` 或 `""`）；`checkin_mark`：`id`/`keyword` + 可选 `date`（补记哪天）、`note`（当天打卡详情）、`done`（默认 `true`，`false` 取消打卡）；`checkin_update`：`id`/`keyword` + 可选 `name`/`detail`/`remindAt`（`""` 关闭提醒），或传 `date`+`note` 单独写某天的打卡详情；`checkin_rename`：`id`/`keyword` + `name`；`checkin_delete`：`id`；打卡专注用 `focus_start` 传 `ck_id`（或 `checkin_id`/`ck_keyword`）+ `countup:true`，或直接 `POST /api/study/checkin/focus`；`focus_decide(done)` 会顺带打卡并把时长/反馈写进当天详情；按计划打卡：`checkin_plan` 传 `id`/`keyword` + `plan`（步骤文字数组，或 `[{id,text}]` 保留已有步骤 id），`checkin_step` 传 `id`/`keyword` + `step_id` 或 `step_index`（0 开始）+ 可选 `date`/`done`/`note`
- `mistake_add`：`subject`/`text`/`why`/`category`/`tags` + `item_kind`（`mistake` 或 `doubt`，默认 `mistake`；REST `/api/study/apply` 里不能用 `kind`，因为顶层 `kind` 是操作名；`/api/study/mistake/add` 与 MCP 可直接用 `kind`）；`mistake_update`：`id` + 可选 `item_kind`/`subject`/`category`/`tags`/`text`/`why`（不动复习进度；`category:""` 清分类，`tags:[]` 清标签）；`mistake_review` / `mistake_delete`：`id`
- `focus_start`：`minutes` 或 `countup:true`；绑定 `plan_id`（或 `planId`/`review_id`）/ `id`·`keyword`·`text`（待办）/ `ck_id`·`checkin_id`·`ck_keyword`（打卡）/ `free:true`
- `focus_pause` / `focus_resume` / `focus_end` / `focus_cancel` / `focus_recall` / `focus_decide`（`done`/`again`/`later`）
- `focus_result_save`：`at`（可选，默认当前轮/今天最后一次）+ `text`（可选）+ `images`（可选，`/api/study/upload_image` 返回的 `{file,name,mime}` 数组，最多 6 张）；文字与图片都空即清空，不删专注记录；界面里待办条目的「专注」会直接 `focus_start` 绑这条待办
- `course_add`：`name`/`day`(1-7)/`start`/`end`/`place` + `rawWeek` 文本或 `weeks` 数组（不传=每周）；`course_update` / `course_delete`：`id` 或 `keyword`
- `goal_add`：`title`（兼容 `text`）/`why`/`steps`；`goal_update`：`id`/`keyword`/`title` + `add_step`/`done_step`/`status`/`why`；`goal_done` / `goal_delete`
- `day_log`（别名 `daylog_add`）：`day`（或 `date`）/`study_min`/`play_min`/`topics`/`note`/`mode`
- `due_add` / `due_update` / `due_delete`（`id` 或 `keyword`）

## 4. 已知问题（碰到先按这里处理，别反复重试）

- **MCP 的 `study_review_stage_add` 可能报 `E_NOTFOUND 没找到这条复习计划`**，即使 id 正确 —— 参数没透传到后端。改走 REST：`POST /api/study/review/stage_add` 或 `{"kind":"review_stage_add","id":...,"text":...}`。
- `course_add` 在部分版本只进内存、不落盘：`state` 里能看到，重启就没了。可用 `course_delete` 收掉。
- `daylog_delete` 未实现（`E_NOT_MIGRATED`），学习日志只能写/改，不能删。写之前确认日期。
- `review` 的 `date` 必须真实存在；旧版本对空日期不校验会写进隐形脏数据，先自检版本。
- 直接改 `domain.db` 前先备份；应用运行时内存态可能覆盖回写。

## 5. 生成计划 JSON 给用户导入

没有本机访问权限时，生成这个格式，让用户在「AI 与外部接入 → 粘贴导入计划」里贴入（幂等合入）：

```json
{
  "format": "whalepet-study-plan",
  "version": 1,
  "reviewPlans": [
    {"subject": "离散数学", "chapter": "图论 · 学习", "date": "2026-12-24",
     "at": "09:00", "priority": 1, "note": "读到连通性", "stages": ["读定义", "证握手定理"]}
  ],
  "todos": [
    {"text": "整理本周错题", "date": "2026-12-24"}
  ]
}
```

字段名必须是 `reviewPlans` 与 `todos`；写错会明确报错，不会假装修导成功。

## 6. 工作规范（按用户当前请求操作）

**按请求行动**：用户问「今天有什么/要提醒什么」时调 `study_today` 或 `GET /api/study/today`，口语化地说今天要做的待办、没打的卡、到期错题/疑惑、计划、临近倒数日和课程即可，不必拉完整快照；用户明确要求「帮我排计划/拆阶段」时再按下面规则，并通过接口写入（写完回读核对）。不要未经用户确认就批量改写、顺延或删除已有数据；所有页面功能都已有接口（见 `capabilities`），界面本身会处理计划/详情/标签/打卡专注等复杂操作。

1. **先草稿，后写入。** 任何写操作前把草稿给用户看：一个任务一行，带具体日期和星期，任务下缩进列出小阶段。用户确认后再调接口。
2. **一个任务拆 3–6 个小阶段，每段写成「阅读 §X.X 标题 → 会：…」。** 前半给定位（读哪个小节），后半给可验收的能力。
   好：`阅读 §3.3 握手定理，会：独立证明握手定理并解度序列题`；
   差：`掌握握手定理`（没法验收）、`9.3`（只有编号没有动作）。
   一次读 1–2 个小节，别把整章塞进一段。
3. **节号用用户笔记里的编号**，不要用别的版本：离散数学按 `08-图论 §1–§8`、`10-特殊图 §4–§5`、`09-树`；数据结构按 `第10章 内排序 一–八`、`第11章 查找 一–七`。不确定时先读笔记的标题再看，别凭教材目录猜。
4. **作业类阶段**写成「做第 X 章课后题（哪几类题）+ 核对答案 + 错题进错题本」，别只写"做作业"。
5. **复习和作业放同一天。** 一个章节通常是两条计划：`<章节> · 学习`（学习当天）、`<章节> · 复习与作业`（隔一天，阶段里最后一个才是「做课后作业」）。不要把复习和作业拆到两天。
6. **只排用户说过的。** 用户只说"明天学图论"就只排学习那一条，别自动补复习和作业。
7. **跨天用多条计划**，因为小阶段没有日期。
8. **排之前先查**，看已有计划和逾期，别排重复；逾期堆积用 `review_shift` 的 `only_overdue:true, days:0` 一键顺延，别逐条改。
9. **排完复核**：回读列表确认条数和 `stageTotal` 对不对。
10. **讲述结果**要口语化：哪天做什么、分几步，别念 JSON 或工具返回原文。
11. **专注场景**：用户说"开始专注/正计时做某任务"，计划绑 `plan_id`、待办绑 `id`/`keyword`；`focus_start` 传 `countup:true`。结束直接 `focus_end`，不让用户写反馈；要重来用 `focus_decide` 的 `again`，别再 `focus_start`。
12. **专注成果**：成果完全可选（文字、图片或留空都行），不要强制用户填；界面可点选图片或直接拖入成果区域；用户说“记一下成果/这几张图放专注里/成果写错了/清掉成果”时用 `study_focus_result_save`（图片先上传拿 `file`）；结束前已填未保存的草稿界面会自动保存，结束后也可用 `focus_result_save` 改或清空。
13. **错题与疑惑**：用户说做错的题/错题记 `kind=mistake`；说没弄懂、疑问、卡住的知识点记 `kind=doubt`，都可用 `study_mistake_add`（别把疑惑记成错题，也不要另开一套待办）；有明确分类/标签时一起传 `category` 和 `tags`（没提就留空，不要硬编）。查某类/某分类/某标签用 `study_mistake_list` 的 `kind`/`category`/`tag`/`q` 筛选；用户要看某条详情用 `study_mistake_detail`（或界面点进去），改文字/类型/分类/标签用 `study_mistake_update`，回复时说清是「错题」还是「疑惑」。
14. **课表问题**：先用 `week1` 和当天日期算出当前周，再按 `weeks.includes(当前周)` 判断，不要假设每周都上；`week1` 未设置时说明情况，别臆测周次。
15. **打卡专注与打卡详情**：用户想专注完成一个打卡习惯时用 `study_checkin_focus`（或界面打卡条目的「专注」「进入专注」）；想顺带打卡就在专注结束后 `study_focus_decide` 传 `done`，明确只想记时长不打卡就传 `later`。打卡专注完成后本轮专注时长和 `focus_end` 的 `feedback` 会自动累加/写进当天 `notes`；已经打过卡也不会多加天数，但会补上时长和反馈。用户说「设个 XX 点提醒打卡」「改一下打卡要求/详情」「看以前打卡记录/某天写了什么」时，分别用 `checkin_update` 的 `remindAt`/`detail` 和 `study_checkin_detail`（REST `GET /api/study/checkin/detail`）；给某天补写文字详情用 `checkin_update` 传 `date`+`note`，补卡用 `checkin_mark` 传 `date`+`note`（取消某天打卡用 `checkin_mark` 传 `done:false`，历史备注会保留）。`remindAt` 到点且当天未打卡时桌宠会自动弹气泡和系统通知提醒。用户说「给这个打卡订个计划/排几个步骤」「把步骤改一下/删一步/调顺序」时用 `study_checkin_plan`（整份 `plan` 覆盖保存；要保留已打过的步骤进度就原样带上已有步骤的 `id`）；用户说「按计划打卡/第 N 步做完了/勾一下第一步」时先用 `study_checkin_detail` 拿 `plan` 步骤 id，再用 `study_checkin_step` 传 `step_id`（或 `step_index`）勾选；`checkin_list`/`checkin_detail` 返回里带 `plan`（步骤 `[{id,text}]`）与 `planDays`（每天已勾的步骤 id 列表），全部步骤勾完自动打上当天的卡。
16. **今日事项输出**：用户问今天有什么时，用 `study_today` 挑 1–3 件最紧的（逾期待办/到期错题/未打卡）说明，语气自然，不要念字段、不要一次倒完所有 JSON；没有事项就如实说今天没有要紧事项。
17. **待办详情与子项**：用户问「那条待办有哪些进展/子项」用 `study_todo_detail`；勾子项用 `study_todo_entry_toggle`，加进展用 `study_todo_entry_add`，别把进展硬塞进待办文字里。

## 7. 接口目录（由 study_registry.py 自动生成，勿手改）

### MCP 工具

- `study_review_add`：新增一条学习计划并排到某一天。subject=科目，chapter=章节/主题，date=复习日期 YYYY-MM-DD（必填），at=可选提醒时间 HH:MM 或 YYYY-MM-DDTHH:MM，note=备注，priority=0 普通/1 重要/2 紧急，stages=可选小阶段文字数组（如 ["看例题","默写公式"]，后续可用 stage 工具打勾/删除）。
- `study_review_update`：修改一条学习计划。id 从 study_review_list 拿；可改 subject/chapter/date/note/priority/done/at（传 at="" 可清空提醒）。
- `study_review_done`：把一条学习计划标记完成或重新排上。id 从 study_review_list 拿，done=true 完成 / false 取消。
- `study_review_delete`：删除一条学习计划。id 从 study_review_list 拿。
- `study_review_stage_add`：给学习计划加一个小阶段/子步骤。id=学习计划 id，text=阶段内容（如“看例题”“默写公式”）。
- `study_review_stage_toggle`：勾选/取消勾选学习计划的小阶段，完成时记录 doneAt 并写入计划记录。id=计划 id，stage_id=小阶段 id；done 不传则切换状态。
- `study_review_stage_delete`：删除学习计划里的一个小阶段。id=计划 id，stage_id=小阶段 id。
- `study_review_plan`：AI 帮用户批量排学习计划：items 每条 {subject, chapter, date, at?, note?, priority?, stages?}，stages 可带小阶段文字数组；按 科目+章节+日期+at 去重（同一天同一章想排两轮，给不同 at 即可）。
- `study_review_shift`：批量调整学习计划日期：days 必填（整数，可负）。默认把所有未完成计划整体平移 date+days；only_overdue=true 时只顺延逾期未完成的（新日期=今天+days，days=0 即顺延到今天）；可用 ids 限定条目，include_done=true 才包含已完成。
- `study_todo_add`：新增一条学习待办。text=内容，date=YYYY-MM-DD，at=YYYY-MM-DDTHH:MM。
- `study_todo_update`：修改一条待办（按 id 或 keyword 找到）。可改 text/date/at，clear_at=true 清提醒时间。
- `study_todo_done`：完成一条待办（done=false 可把误点完成的待办恢复为未完成）。id、keyword 或 text（关键词）任选其一。
- `study_todo_delete`：删除一条待办。id 或 keyword 二选一。
- `study_todo_entry_add`：给待办加一条子项/进展。id 或 keyword 定位待办，text=内容。
- `study_todo_entry_toggle`：勾选/取消待办的一条子项。id 或 keyword 定位待办，entry_id=子项 id（不填默认最后一条）。
- `study_todo_entry_delete`：删除待办的一条子项。id 或 keyword 定位待办，entry_id=子项 id（不填默认最后一条）。
- `study_checkin_add`：新增一个每日打卡习惯。name=名称（必填）；detail=详情说明/打卡要求（可选，如「背 50 个新词」）；remindAt=每日提醒时间 HH:MM（可选，到点且当天未打卡时桌宠提醒，空串表示不提醒）。
- `study_checkin_mark`：给打卡任务打卡（默认打今天的卡）。id 或 keyword 定位任务；可选 date=YYYY-MM-DD（支持补记过去某天）、note=本次打卡详情/备注（存进该日历史记录，已打卡时再传 note 只更新详情）、done=false 取消该日打卡（默认 true）。
- `study_checkin_update`：修改打卡任务详情说明、每日提醒时间或名称，也可编辑某天历史打卡的详情备注。id 或 keyword 定位任务；detail=任务详情说明（空串清空）；remindAt=每日提醒时间 HH:MM（空串关闭提醒）；name=改名（可选）；另传 date（YYYY-MM-DD，默认今天）+ note=详情内容 可单独修改/补写某一天的打卡详情而不改变打卡勾选状态。
- `study_checkin_rename`：给打卡任务改名。id 或 keyword 定位，name=新名字。
- `study_checkin_delete`：删除一个打卡任务（连同历史打卡记录）。
- `study_checkin_plan`：给打卡任务提前订好/修改「按计划打卡」的步骤（有序列表，最多 30 步）。id 或 keyword 定位任务；plan=步骤文字数组（也可传 [{id,text}] 保留步骤 id；传空数组清空计划）。每天按步骤顺序打卡，全部步骤完成自动打上当天的卡。
- `study_checkin_step`：按计划打卡：勾选/取消某天的某个计划步骤。id 或 keyword 定位任务；step_id 或 step_index（0 开始）指定步骤；date=YYYY-MM-DD 默认今天；done=false 取消该步骤；可选 note=本次记录。全部步骤勾完自动算当天已打卡，未勾完则不打卡。
- `study_mistake_add`：记一条错题或疑惑。kind=mistake（默认，做错的题）/doubt（没弄懂的疑惑）；text=题目/错在哪或疑惑内容，subject=科目，why=错因/正确思路或卡点（可选），category=分类（如 概念/计算/审题/思路/公式/其他），tags=标签字符串数组（如 ["极限","易错"]）。
- `study_mistake_update`：修改一条错题/疑惑的文本、错因、科目、类型、分类或标签（保留复习进度）。id 必填；kind=mistake/doubt，category 传空串可清分类，tags 传 [] 或新数组覆盖。
- `study_mistake_review`：把一条错题或疑惑过一遍（按间隔进入下一档或归档）。id 从列表拿。
- `study_mistake_delete`：删除一条错题或疑惑。
- `study_focus_start`：开始一轮专注。默认倒计时：minutes=分钟数（默认25）；传 countup=true 改成正计时（从 0 开始，不暂停就一直累计，忽略 minutes）。绑定可选：不传=自由专注，传 plan_id 绑到一条学习计划（可在任务详情进入专注），传 id/keyword/text 绑待办，传 ck_id 绑打卡（界面点打卡的「专注」也走这个）；free=true 强制自由专注。
- `study_focus_pause`：暂停当前专注（正计时暂停期间不累计时长）。
- `study_focus_resume`：继续暂停中的专注（正计时从暂停的累计时长接着往上走）。
- `study_focus_end`：结束当前专注并生成一条专注记录。正计时按实际累计秒数记 sec；关联学习计划时会同时把本轮专注记录写进计划记录。
- `study_focus_cancel`：放弃/收起当前专注轮次（不记记录）。
- `study_focus_recall`：给某轮专注写/清空回顾。text=回顾内容，at=轮次时间戳（默认今天最后一轮），base_rev 防覆盖。
- `study_focus_result_save`：记录/修改/清空某轮专注的成果（可选）：text=文字，images=图片引用数组（/api/study/upload_image 返回的 {file,name,mime}）；text 与 images 都为空即清空。at=轮次时间戳，省略默认当前轮或今天最后一轮。
- `study_focus_decide`：对刚结束的专注做决定。action=done 完成待办 / again 再来一轮 / later 等下再说。
- `study_course_add`：加一门课。name=课程名，day=1..7（周一到周日），start=HH:MM；可选 end/place；周次可传 weeks 数组（如 [1,2,3,4,6,7,8]）或 rawWeek 文本（如 '1-8周'、'1-4周,6-8周'、'单周'，不传=每周）。
- `study_course_update`：改课表条目（按 id 或 keyword 定位课程名）。可改 name/day/start/end/place/weeks/rawWeek。
- `study_course_delete`：删掉课表里的一门课。id 或 keyword（课程名）二选一。
- `study_goal_add`：新增一个目标。title（兼容别名 text）=目标名，why=原因，steps=步骤文本数组。
- `study_goal_update`：更新目标（按 id 或 keyword/title 定位）。可 add_step=加一步，done_step=划掉匹配的一步，status=active/paused/done，why=更新原因。
- `study_goal_done`：把目标标成完成（done=false 重新开始）。id 或 keyword 定位。
- `study_goal_delete`：删除一个目标。id 或 keyword 定位。
- `study_daylog_add`：记/改一条每日学习日志。day=YYYY-MM-DD（默认今天，兼容 date），study_min/play_min=分钟，topics=学了什么数组，note=备注，mode=add 累加（默认）/set 覆盖。
- `study_due_add`：加一个倒数日。name=事件名，date=YYYY-MM-DD。
- `study_due_update`：改倒数日（keyword 或 id 定位，可改 name/date）。
- `study_due_delete`：删一个倒数日（keyword 或 id 定位）。
- `study_snapshot`：读取完整学习快照：复习计划、待办、打卡、错题与疑惑、专注、课表、目标、倒数日、学习日志与今日/逾期统计。
- `study_today`：读取今天要提醒的事项（轻量，用户只问今日安排时调用）：待办到期/逾期、未打卡习惯、今日到期的错题与疑惑、今日/逾期学习计划、最近倒数日、今日课程与当前专注状态；含 summary 计数和 reminders 数组。
- `study_review_list`：只看学习计划列表（科目/章节/日期/提醒/完成状态/小阶段 stages 与完成数/记录 records/今日到期与逾期数）。
- `study_todo_list`：看待办列表与今日/逾期统计。
- `study_todo_detail`：看一条待办详情（含全部子项/进展与是否到期）。id 或 keyword 定位。
- `study_checkin_list`：查看打卡习惯列表（含连续天数/累计/今天是否已打，以及任务详情 detail、每日提醒时间 remindAt、历史打卡详情 notes、按计划打卡的步骤 plan 与每日步骤进度 planDays）。
- `study_checkin_detail`：查看单个打卡任务的完整详情：detail（打卡要求/说明）、remindAt（每日提醒时间）、streak/total、days 与 notes（每天打卡的时间、专注时长 focusSec、详情备注 text）、plan（订好的计划步骤 [{id,text}]）与 planDays（每天已勾选的步骤 id）。id 或 keyword 定位。
- `study_checkin_focus`：以某个打卡习惯开始「打卡专注模式」（正计时，绑定该习惯，跳转由界面处理）。id 或 keyword 定位打卡；结束后用 study_focus_end，再 study_focus_decide(action=done) 会顺带打今天的卡，并把本轮专注时长与反馈写进当天打卡详情 notes。
- `study_mistake_list`：查看错题与疑惑列表（含 kind=mistake/doubt、分类 category、标签 tags、下次复习日、阶段、到期状态）。可按 kind（mistake=错题，doubt=疑惑）、subject、category、tag、q（关键词）、due=true 筛选。
- `study_mistake_detail`：看一条错题/疑惑详情（完整内容、错因/卡点、分类、标签、复习进度与日期）。
- `study_focus_status`：查看当前专注状态：正在走/暂停/结束后待决定、今日与本周专注统计。
- `study_course_list`：查看课表（按星期/节次，含 weeks/rawWeek 周次；按第 1 周 week1 换算当前周）。
- `study_goal_list`：查看目标列表（含步骤、完成进度与状态）。
- `study_daylog_list`：查看每日学习日志（按日期）。
- `study_export_plan`：导出整份学习计划 JSON（复习计划+待办）。
- `study_import_plan`：导入一份学习平台导出的计划 JSON（plan 字段是导出文件格式），幂等合入复习计划与待办。

### REST 便捷写入

- `POST /api/study/review/add` → `review_add`
- `POST /api/study/review/update` → `review_update`
- `POST /api/study/review/done` → `review_done`
- `POST /api/study/review/delete` → `review_delete`
- `POST /api/study/review/stage_add` → `review_stage_add`
- `POST /api/study/review/stage_toggle` → `review_stage_toggle`
- `POST /api/study/review/stage_delete` → `review_stage_delete`
- `POST /api/study/review/plan` → `review_plan_ai`
- `POST /api/study/review/shift` → `review_shift`
- `POST /api/study/todo/add` → `todo_add`
- `POST /api/study/todo/update` → `todo_update`
- `POST /api/study/todo/done` → `todo_done`
- `POST /api/study/todo/delete` → `todo_delete`
- `POST /api/study/todo/entry_add` → `todo_entry_add`
- `POST /api/study/todo/entry_toggle` → `todo_entry_toggle`
- `POST /api/study/todo/entry_delete` → `todo_entry_delete`
- `POST /api/study/checkin/add` → `checkin_add`
- `POST /api/study/checkin/mark` → `checkin_mark`
- `POST /api/study/checkin/update` → `checkin_update`
- `POST /api/study/checkin/rename` → `checkin_rename`
- `POST /api/study/checkin/delete` → `checkin_delete`
- `POST /api/study/checkin/plan` → `checkin_plan`
- `POST /api/study/checkin/step` → `checkin_step`
- `POST /api/study/mistake/add` → `mistake_add`
- `POST /api/study/mistake/update` → `mistake_update`
- `POST /api/study/mistake/review` → `mistake_review`
- `POST /api/study/mistake/delete` → `mistake_delete`
- `POST /api/study/focus/start` → `focus_start`
- `POST /api/study/focus/pause` → `focus_pause`
- `POST /api/study/focus/resume` → `focus_resume`
- `POST /api/study/focus/end` → `focus_end`
- `POST /api/study/focus/cancel` → `focus_cancel`
- `POST /api/study/focus/recall` → `focus_recall`
- `POST /api/study/focus/result_save` → `focus_result_save`
- `POST /api/study/focus/decide` → `focus_decide`
- `POST /api/study/course/add` → `course_add`
- `POST /api/study/course/update` → `course_update`
- `POST /api/study/course/delete` → `course_delete`
- `POST /api/study/goal/add` → `goal_add`
- `POST /api/study/goal/update` → `goal_update`
- `POST /api/study/goal/done` → `goal_done`
- `POST /api/study/goal/delete` → `goal_delete`
- `POST /api/study/daylog/add` → `daylog_add`
- `POST /api/study/due/add` → `due_add`
- `POST /api/study/due/update` → `due_update`
- `POST /api/study/due/delete` → `due_delete`
