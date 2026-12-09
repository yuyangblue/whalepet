# -*- coding: utf-8 -*-
"""鲸鱼娘桌宠 · v132 启动器

背景：从 v130 升 v131 时，main.py 在改版本号那一步把整份源码写坏了（压成一行、
换行全丢），本地没有完整备份。这里用 v130 打包产物里的编译模块（_core/main_core.dat）
做运行时内核，行为和 v130 完全一致，再在外面补上 v131 要加的两样：

1. 版本号 v130 -> 当前版本（改 code object 里的常量）；
2. 三个「值守口子」给模型用：notify_user / inbox_read / inbox_ack。
   一件事要不要吵醒主人，交给模型自己判断，代码只提供工具。

v132 只动前端（「更多」那 8 项也接到了放大聊天窗的齿轮里），内核不用改。

要改后端逻辑就改这个文件；_core/main_core.dat 是不动的内核。
"""

import marshal
import os
import sys

APP_VERSION = "v132"

# v131 新增：值守用的三个工具口子（不想打扰人就别调 notify_user）
_V131_TOOLS = [
    {"type": "function", "function": {
        "name": "notify_user",
        "description": ("真的叫醒主人：桌面气泡 + 系统通知。只有你判断这件事此刻非说不可时才用；"
                        "平常聊天、不紧急的事不要用这个（你的正常回复本来就会显示）。"),
        "parameters": {"type": "object", "properties": {
            "text": {"type": "string", "description": "一句话说清谁、什么事、要他做什么，40 字以内"},
            "level": {"type": "string", "enum": ["urgent", "info"],
                      "description": "urgent 急事（气泡留 12 秒），info 顺口提一句（7 秒）"},
        }, "required": ["text"]}}},
    {"type": "function", "function": {
        "name": "inbox_read",
        "description": "看信箱里还没处理的 QQ 等外部消息（带 id、来源、时间、连发条数）。",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "inbox_ack",
        "description": ("把判断过的消息从信箱里收起来，避免同一条反复判断。"
                        "处理完必须调，不 ack 会一直在信箱里。"),
        "parameters": {"type": "object", "properties": {
            "ids": {"type": "array", "items": {"type": "string"},
                    "description": "inbox_read 或值班清单里给出的 id"},
        }, "required": ["ids"]}}},
]


def _bump(code, old="v130", new="v132"):
    """把 code object 里写死的版本字符串换成新版本（递归处理嵌套 code）。"""
    if not hasattr(code, "co_consts"):
        return code
    consts = []
    for c in code.co_consts:
        if hasattr(c, "co_consts"):
            consts.append(_bump(c, old, new))
        elif isinstance(c, str) and c == old:
            consts.append(new)
        else:
            consts.append(c)
    try:
        return code.replace(co_consts=tuple(consts))
    except Exception:
        return code


def _core_path():
    base = getattr(sys, "_MEIPASS", None)
    if not base:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "_core", "main_core.dat")


def main():
    with open(_core_path(), "rb") as f:
        code = marshal.loads(f.read())
    code = _bump(code)

    here = sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__)
    g = {
        "__name__": "__main__",
        "__file__": here,
        "__builtins__": __builtins__,
        "__package__": None,
        "__doc__": None,
        "__spec__": None,
        "__loader__": None,
    }
    exec(code, g)

    for key in ("AGENT_TOOLS", "TOOL_SPECS", "TOOLS"):
        val = g.get(key)
        if isinstance(val, list):
            have = {t.get("function", {}).get("name") for t in val if isinstance(t, dict)}
            for t in _V131_TOOLS:
                if t["function"]["name"] not in have:
                    val.append(t)
    g["APP_VERSION"] = APP_VERSION


if __name__ == "__main__":
    main()
