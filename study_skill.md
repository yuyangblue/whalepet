---
name: whalepet-study
description: 操作「鲸鱼娘 · 学习平台」的复习计划、待办、打卡、错题、专注、课表与目标。当用户要查今天该复习什么、帮他排复习/学习计划、标记复习完成、导入计划 JSON，或通过本机 MCP/接口改学习数据时使用。
---

# 鲸鱼娘 · 学习平台接入说明

学习平台与桌宠共用同一份本机 `domain.db`，所有写入都走统一幂等入口（`op_id` 去重 + 域版本防覆盖），不会重复或互相覆盖。

## 1. 先拿本机地址和 token

学习平台窗口的「AI 与外部接入」页会显示 `apiBase`（形如 `http://127.0.0.1:18761`）与 `token`。
所有 HTTP 请求都要带请求头 `X-Study-Token: <token>`（或查询参数 `?token=<token>`）。
只监听 `127.0.0.1`，不联网；token 可在桌宠「更多 → 学习平台」重置，重置后旧的立即失效。

## 2. 方式一：MCP（推荐，支持 MCP 的客户端直接挂）

MCP 地址：`{apiBase}/mcp`，请求头带 `X-Study-Token`。JSON-RPC 2.0，支持 `initialize` / `tools/list` / `tools/call`。

可用工具：
- `study_snapshot`：读全部学习数据
- `study_review_list`：只看复习计划与今日到期/逾期统计
- `study_review_add`：排一条复习（`subject` / `chapter` / `date` / `priority` / `note`，`date` 必填，格式 `YYYY-MM-DD`）
- `study_review_update`：改一条复习（改日期 = 拖拽排期，`id` 从 `study_review_list` 拿）
- `study_review_done`：标记复习完成/取消（`id`，`done`）
- `study_review_delete`：删除一条复习（`id`）
- `study_review_plan`：**批量排复习**，传 `items` 数组，按「科目+章节+日期」自动去重，帮用户排计划优先用这个
- `study_todo_add` / `study_todo_done`：增删完成待办
- `study_import_plan`：导入整份计划 JSON

## 3. 方式二：REST（任何能发 HTTP 的 AI / 程序）

```
GET  {apiBase}/api/study/state      读取全部 6 大模块数据
POST {apiBase}/api/study/apply      统一写入，body 为 {"kind":...,"op_id":..., ...参数}
GET  {apiBase}/api/study/export     导出计划 JSON
POST {apiBase}/api/study/import     一键导入计划 JSON，body 为 {"plan": {...}}
```

写入 `kind` 与参数（每个请求都要带唯一的 `op_id` 保证幂等）：
- `review_add`：`subject` / `chapter` / `date` / `priority` / `note`
- `review_update`：`id` + 要改的字段
- `review_done`：`id` / `done`
- `review_delete`：`id`
- `review_plan_ai`：`items`（批量，自动去重）
- `todo_add`：`text` / `date`；`todo_done`：`id` 或 `keyword`
- `checkin_add`：`name`；`checkin_mark`：`id`
- `mistake_add`：`subject` / `text` / `why`；`mistake_review`：`id`
- `focus_start`：`minutes` / `text` / `free`

## 4. 方式三：生成计划 JSON 给用户一键导入

对于不能直接访问本机的 AI（如 GPT / 豆包网页版），生成下面格式，让用户在「AI 与外部接入 → 粘贴导入计划」里贴进去即可（幂等合入）：

```json
{
  "format": "whalepet-study-plan",
  "version": 1,
  "reviewPlans": [
    {"subject": "高数", "chapter": "第三章 积分", "date": "2026-12-25", "priority": 1, "note": "重做课后题"}
  ],
  "todos": [
    {"text": "整理本周错题", "date": "2026-12-24"}
  ]
}
```

## 5. 帮用户排复习的建议做法

1. 先调 `study_review_list` 看已有安排和到期/逾期情况，别排重复。
2. 排期时按「科目+章节+日期」避免撞车；一次多条用 `study_review_plan` / `review_plan_ai`。
3. 排完用一两句话告诉用户排了什么、哪天该过什么，别念工具原始结果。
4. 日期一律用 `YYYY-MM-DD`；拿不准日期时先问用户或从当天往后排。
