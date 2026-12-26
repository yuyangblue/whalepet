# -*- coding: utf-8 -*-
"""v219 工具目录的渐进披露与输出清洗（纯函数，不依赖 GUI / pywebview，便于单测）。

四块能力：
1. 闲聊轮用短能力声明 + 高频点名 + 分组折叠，替代 67 个工具的全量一句话目录；
2. 稳定 system 前缀文本（闲聊 / Agent 两套），利于命中上下文前缀缓存；
3. Agent 轮按需激活工具：高频 + 常驻工具首发，其余通过 ``tool_describe`` 取参数后再下发；
4. PowerShell 重定向时混入的 CLIXML / 进度流噪声清洗。
"""
from __future__ import annotations

import re
from collections import OrderedDict
from typing import Dict, List, Optional, Sequence

# ---------------------------------------------------------------------------
# 分组：按工具名前缀把 60+ 个工具归成几组，用于折叠提示与按需检索。
# 顺序即展示顺序；未命中的归“其他”。
# ---------------------------------------------------------------------------
TOOL_GROUPS: "OrderedDict[str, tuple]" = OrderedDict([
    ("待办与计划", ("todo_", "due_", "schedule_", "plan_")),
    ("学习、专注与周报", ("day_", "focus_", "checkin_", "sprint_", "mistake_", "week_", "month_", "review_")),
    ("课表与教务", ("course_", "jwgl_")),
    ("目标与记忆", ("goal_", "memory_", "persona_")),
    ("联网与文档解析", ("web_", "pdf_", "docx_", "xlsx_", "attach_")),
    ("文件与笔记", ("file_", "dir_", "note_")),
    ("系统、进程与插件", ("shell_", "proc_", "plugin_", "notify_", "pet_", "wardrobe_")),
])

# 闲聊目录里直接点名的高频工具（名字 + 给用户看的极简中文用途）。
# 仅放“用户最常随口触发、且最容易被模型误答成没工具”的写/查入口。
CHAT_PINNED: "OrderedDict[str, str]" = OrderedDict([
    ("todo_add", "记待办"),
    ("day_log", "记学习/娱乐时长和学了什么"),
    ("day_report", "查学习时长汇总"),
    ("review_list", "查学习计划（只读）"),
    ("day_brief", "查今日课表与安排"),
    ("focus_start", "开专注计时"),
    ("checkin_mark", "打卡"),
    ("memory_add", "记长期偏好"),
    ("memory_update", "改写旧记忆"),
    ("pet_dress", "给自己换装/换配色"),
    ("web_search", "联网搜索"),
])

# Agent 首轮默认下发完整 schema 的高频只读/写入工具；
# main.TOOL_ALWAYS（shell/proc/plugin/jwgl/day_* 等）会再并集进来。
CORE_AGENT = {
    "todo_add", "todo_list", "todo_done", "todo_update",
    "todo_entry_add", "todo_entry_toggle",
    "due_add", "day_brief", "day_log", "day_report",
    "sprint_start", "sprint_day", "sprint_check", "sprint_report",
    "review_list",
    "checkin_list", "checkin_mark", "focus_start", "focus_recall",
    "schedule_add", "schedule_list",
    "memory_add", "memory_list", "memory_update", "memory_delete",
    "wardrobe_list", "pet_dress",
    "goal_add", "goal_list",
    "web_search", "web_fetch", "note_append",
    "pet_state", "notify_user",
}

# 工具数超过该阈值才启用“按需激活”；窄意图子集（QQ/待办专项等）通常更小，直接全给，
# 避免多一轮 describe 往返、也降低弱模型漏调概率。
PROGRESSIVE_THRESHOLD = 26

DESCRIBE_TOOL_NAME = "tool_describe"


def group_of(name: str) -> str:
    n = str(name or "")
    for label, prefixes in TOOL_GROUPS.items():
        if any(n.startswith(p) for p in prefixes):
            return label
    return "其他"


def _fn(spec: dict) -> dict:
    return (spec or {}).get("function") or {}


def tool_name(spec: dict) -> str:
    return str(_fn(spec).get("name") or "").strip()


def tool_desc(spec: dict) -> str:
    return str(_fn(spec).get("description") or "").replace("\n", " ").strip()


def names_of(specs: Sequence[dict]) -> List[str]:
    return [tool_name(s) for s in specs if tool_name(s)]


def group_counts(specs: Sequence[dict]) -> "OrderedDict[str, int]":
    counts: "OrderedDict[str, int]" = OrderedDict()
    for s in specs:
        n = tool_name(s)
        if not n:
            continue
        g = group_of(n)
        counts[g] = counts.get(g, 0) + 1
    return counts


# ---------------------------------------------------------------------------
# 1+2：闲聊轮短目录
# ---------------------------------------------------------------------------
STABLE_CHAT_RULES = (
    "【你的能力与工具】你可以帮用户记待办、打卡、开专注、记录与汇总学习/娱乐时长、"
    "查课表和今日安排、管理日程目标、联网查资料、读写笔记文件、给自己换装换配色，以及通过插件操作 QQ 等。"
    "聊天里发表情包用 chat_sticker（气氛合适时也可以主动发一张，别连发）；"
    "要看图片、表情包或 QQ 空间图片时用 image_see（链接/dataUrl/本地路径都行）；"
    "学习计划只用 review_list 查看和提醒，不能新增、修改、标记完成、改期或拆小阶段；具体学习计划由外部 AI 写入或主人在独立学习平台编辑，和桌宠共用同一份数据。"
    "真正读写数据或执行命令时，系统会自动进入带完整参数和确认卡的执行模式；"
    "因此不要回答“我没有工具 / 加不进去 / 只能先存着 / 等能用了再补”，"
    "也不要让用户自己换个时间手动补记。需要确认时系统会弹出卡片，用户批准后即落库。"
)


def compact_catalog(specs: Sequence[dict]) -> str:
    """生成闲聊轮注入的精简能力块：固定声明 + 高频点名 + 分组折叠。

    目标长度控制在约 1000 字符内（旧版逐工具首句约 2500 字符）。
    """
    by_name = {tool_name(s): s for s in specs if tool_name(s)}
    pin_lines = []
    for name, label in CHAT_PINNED.items():
        if name in by_name:
            pin_lines.append("%s（%s）" % (name, label))
    counts = group_counts(specs)
    group_line = "、".join("%s %d" % (g, c) for g, c in counts.items() if c)

    parts = [STABLE_CHAT_RULES]
    if pin_lines:
        parts.append("常用入口：" + "；".join(pin_lines) + "。")
    if group_line:
        parts.append("其余能力按组提供：" + group_line + "；进入执行模式后按需展开，不必在闲聊里罗列参数。")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# 3：Agent 固定规则（稳定前缀；易变的插件实时状态仍追加在后面）
# ---------------------------------------------------------------------------
STABLE_AGENT_RULES = (
    "【数据口径与工具选择】\n"
    "1. 上课时长由系统按课表自动合并（连堂/重叠去重）计入 day_report 的 class_min，"
    "不要用 shell_run 或文件读取去翻 data.json / domain.db，也不要把课表时间再写进 "
    "day_log.study_min；day_log 只记录课外自述自习、娱乐时长和当天学了什么（topics/note）。\n"
    "2. 学习、课表、待办、打卡、专注、记忆等一律优先用对应专用工具；"
    "一个长期项目下的多次进展/子任务用 todo_entry_add 挂到同一条父待办，不要重复新建同名待办；"
    "shell_run 只用于专用工具覆盖不到的命令，且不要递归扫描整个用户目录或应用数据目录。\n"
    "3. 写操作（如 day_log、sprint_check、todo_add、文件写入、命令执行）会先弹确认卡，用户批准后才真正执行，"
    "不要在等待批准时重复发起同一写入。\n"
    "7. 有期限的小计划用 sprint_start 建立，每日打卡/进度用 sprint_check，补排或修改某一天用 sprint_day，"
    "查询连打/断档/剩余天数用 sprint_report；它和 day_log 是两笔账，不要互相写。\n"
    "8. 学习计划只用 review_list 查今天该过/逾期几条和每条内容，用来提醒或回答；"
    "不能新增、修改、标记完成、改期、加/删小阶段或批量排计划——具体学习计划由外部 AI 写入或主人在独立学习平台编辑。"
    "主人让你排计划或改计划时，直接说明这一点并建议去学习平台或找外部 AI，别用 shell 翻库。\n"
    "4. 若当前工具列表里没有某个低频工具的参数，先调用 tool_describe 按名称或关键词取回参数说明，"
    "再在后续步骤调用它；tool_describe 本身不执行业务操作。\n"
    "5. 没有真实工具调用和工具返回，不得声称已经发送、已经写入、已经弹出确认卡或已经执行成功；"
    "工具返回 need_approve/action_id 后，才提示用户去点确认。承接上文的短句（如“发你好”“再试试”）"
    "应结合历史补全参数并直接调用对应工具，不能要求用户使用固定关键词。\n"
    "6. 用户要求总结某个 QQ 群/私聊“上次总结后的新消息”时，先用 qq_summary_new 取增量；"
    "总结正文生成后再用返回的 token 调 qq_summary_commit 记录水位。普通 qq_history 翻记录、"
    "关键词问答和指定时间段总结都不要提交水位；返回 gap=true 时，除非用户明确同意跳过缺口，"
    "否则不要提交。该水位只是鲸鱼娘自己的总结进度，不代表 QQ 已读，也不能调用 mark_* 接口。\n"
    "8. 记忆可以自己整理：发现明显过时、重复或没用的旧记忆时，先用 memory_list 核对，"
    "能用 memory_update 改成新说法就改写，确定不要了才 memory_delete；仍有用的信息别删。"
    "用户让你换衣服、换配色或打扮时，用 wardrobe_list 看可选项、pet_dress 给自己换；一次只改一个部位或主题。\n"
    "9. 只说不做是不合格的：凡是要查询、读取、写入、修改或执行动作，必须在本轮直接发起工具调用"
    "（参数不确定就先调用 tool_describe 或相应查询工具）。禁止只回复“我去查一下 / 让我看看 / 稍等”"
    "然后停住；拿到工具结果后，再用自己的语气回答用户。"
)


def pool_hint(specs: Sequence[dict]) -> str:
    """折叠模式下告诉模型还有哪些工具组可 describe（只给组名与数量，不给 schema）。"""
    counts = group_counts(specs)
    if not counts:
        return ""
    return "可通过 tool_describe 按需展开的工具组：" + "、".join(
        "%s(%d)" % (g, c) for g, c in counts.items() if c) + "。"


# ---------------------------------------------------------------------------
# 4：Agent 渐进工具选择
# ---------------------------------------------------------------------------
def describe_tool_spec() -> dict:
    return {
        "type": "function",
        "function": {
            "name": DESCRIBE_TOOL_NAME,
            "description": (
                "按需查看当前未展开工具的完整说明与参数。知道工具名时用 names 精确获取；"
                "只知道想做什么时用 query 按关键词检索工具名。本工具只返回说明，不执行操作。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "要查看参数的工具名列表，最多 8 个",
                    },
                    "query": {
                        "type": "string",
                        "description": "需求关键词，例如：错题、教务、月报、定时、文件",
                    },
                },
            },
        },
    }


def select_agent_tools(
    filtered: Sequence[dict],
    activated: Optional[set] = None,
    *,
    progressive: bool = True,
    threshold: int = PROGRESSIVE_THRESHOLD,
    core: Optional[set] = None,
) -> List[dict]:
    """决定本轮真正下发给模型的工具 schema。

    - 非渐进 / 工具数未超阈值：原样返回（窄意图子集、后台任务走这里）；
    - 渐进且超阈值：只保留 core ∪ activated；main 会再追加插件工具与 tool_describe。
    """
    filtered = list(filtered)
    if not progressive or len(filtered) <= threshold:
        return filtered
    keep = set(core or CORE_AGENT)
    keep |= set(activated or ())
    return [s for s in filtered if tool_name(s) in keep]


def _score(spec: dict, query: str) -> int:
    q = str(query or "").strip().lower()
    if not q:
        return 0
    n = tool_name(spec).lower()
    d = tool_desc(spec).lower()
    g = group_of(tool_name(spec))
    score = 0
    for tok in re.split(r"[\s,，、/]+", q):
        tok = tok.strip()
        if not tok:
            continue
        if tok in n:
            score += 5
        if tok in d:
            score += 2
        if tok in g:
            score += 3
    return score


def describe_result(
    all_specs: Sequence[dict],
    names: Optional[Sequence[str]] = None,
    query: str = "",
    *,
    limit: int = 8,
) -> dict:
    """tool_describe 的执行结果：names 给完整参数；query 只给候选名+一句话。"""
    by_name = {tool_name(s): s for s in all_specs if tool_name(s)}
    names = [str(n).strip() for n in (names or []) if str(n).strip()]

    if names:
        picked = []
        missing = []
        for n in names[:limit]:
            s = by_name.get(n)
            # 提示词里插件工具常省略 px_ 前缀，模型照抄时也帮着认回来
            if s is None and ("px_" + n) in by_name:
                n = "px_" + n
                s = by_name.get(n)
            if s is None:
                missing.append(n)
                continue
            fn = _fn(s)
            picked.append({
                "name": n,
                "description": fn.get("description") or "",
                "parameters": fn.get("parameters") or {"type": "object", "properties": {}},
            })
        return {
            "ok": True,
            "activated": [p["name"] for p in picked],
            "missing": missing,
            "tools": picked,
            "hint": "以上工具参数已给出，下一步可直接发起对应调用。",
        }

    q = str(query or "").strip()
    if not q:
        return {"ok": False, "summary": "给我工具名 names，或用 query 说要做什么。"}
    ranked = []
    for s in all_specs:
        sc = _score(s, q)
        if sc > 0:
            ranked.append((sc, s))
    ranked.sort(key=lambda x: (-x[0], tool_name(x[1])))
    cands = []
    for _, s in ranked[:limit]:
        n = tool_name(s)
        first = tool_desc(s).split("。")[0]
        if len(first) > 80:
            first = first[:80] + "…"
        cands.append({"name": n, "group": group_of(n), "brief": first})
    return {
        "ok": True,
        "query": q,
        "candidates": cands,
        "hint": "用 names 传入需要的工具名以获取完整参数（最多 %d 个）。" % limit,
    }


# ---------------------------------------------------------------------------
# PowerShell CLIXML / 进度流清洗
# ---------------------------------------------------------------------------
_CLIXML_BLOCK = re.compile(r"<Objs\b[\s\S]*?</Objs>", re.IGNORECASE)
_XML_TAG_LINE = re.compile(
    r"^\s*(?:#<\s*CLIXML|<\?xml\b|<Objs\b|</Objs>|<TN\b|<MS\b|<PR\b|<AV\b|<AI\b|"
    r"<Nil\b|<PI\b|<PC\b|<T\b|<SR\b|<SD\b|<I64\b|<Obj\b|</[A-Za-z_][\w.]*>)"
    r"[^<>]*(?:>[\s\S]*)?$",
    re.IGNORECASE,
)


def clean_ps_output(text: str) -> str:
    """剥掉 PowerShell 重定向时混入的 CLIXML 序列化/进度行，保留正常命令输出。

    只在检测到 CLIXML 特征时才按行过滤，避免误伤恰好含尖括号的普通结果。
    """
    s = str(text or "")
    if not s:
        return ""
    noisy = ("CLIXML" in s or "<Objs" in s or "System.Management.Automation" in s
             or "<TN RefId" in s or "<MS>" in s)
    if not noisy:
        return s.rstrip()

    s = _CLIXML_BLOCK.sub("", s)
    kept: List[str] = []
    for line in s.splitlines():
        stripped = line.strip()
        if not stripped:
            kept.append("")
            continue
        if stripped == "#< CLIXML":
            continue
        # 一整行都是 XML 标签/序列化片段（含被截断、只有开头标签的情况）。
        if _XML_TAG_LINE.match(line):
            continue
        # 同一行里夹着大段 XML 对象（如 “退出码 0；<Objs...”），保留标签前的可读前缀。
        if "<Objs" in line or "System.Management.Automation" in line:
            head = re.split(r"<Objs\b|#<\s*CLIXML", line, maxsplit=1)[0].rstrip()
            if head:
                kept.append(head)
            continue
        kept.append(line)
    out = "\n".join(kept)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()
