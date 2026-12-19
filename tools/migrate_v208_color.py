# -*- coding: utf-8 -*-
"""v208 旧青蓝色族 -> 角色靛蓝色族 的等明度迁移（只改 style.css 首个 :root 之外）。

设计：保持各档原有明度与用途层级，仅把色相从旧深海青转到 S2 靛蓝；
暖棕/纸色/粉/绿/橙等材质与功能色不在表内，保持不动。
幂等：替换后旧 hex 消失，重复运行计数为 0。
"""
import re, sys
from pathlib import Path

CSS = Path(__file__).resolve().parents[1] / "style.css"

# 旧 hex(无#小写) -> 新 hex
MAP = {
    # —— 操作主色 / 深压（实心按钮、发送、保存、主色文字）——
    "285f86": "3b5ea8",
    "1f6187": "2b477e",
    "3e6e85": "3b5ea8",
    # —— 品牌渐变亮/中端（打卡条、专注主按钮、发送、配置主按钮）——
    "6bb5ce": "6e8ad4",
    "5c9fbf": "4666b0",
    "5e9fbf": "4666b0",
    "7fb8cf": "8fa6e0",
    "8fc4da": "a9bbe9",
    "9cc7de": "a9bbe9",
    # —— 深藏青标题/横幅/深色块 ——
    "223653": "22335c",
    "1c3149": "22335c",
    "243447": "22335c",
    "31465c": "2e3d61",
    # —— 次级/三级文字灰蓝（保持层级，转靛灰）——
    "40607a": "3c4e75",
    "7c93a4": "64748f",
    "7c8a99": "64748f",
    "8a97a5": "8290b0",
    "93a1ac": "8290b0",
    # —— 浅靛边框/分隔（较明显一档 / 极浅一档）——
    "cfe2ec": "d3dbef",
    "c9dee8": "d3dbef",
    "dce5ed": "e3e8f5",
    "dce5ea": "e3e8f5",
    "dce5ee": "e3e8f5",
}

s = CSS.read_text(encoding="utf-8")
m = re.search(r":root\{", s)
if not m:
    print("NO :root"); sys.exit(1)
# 找到首个 :root 块结束花括号（无嵌套，变量块内无 {}）
depth = 0; end = None
for i in range(m.start(), len(s)):
    if s[i] == "{": depth += 1
    elif s[i] == "}":
        depth -= 1
        if depth == 0:
            end = i + 1; break
head, body = s[:end], s[end:]

counts = {k: 0 for k in MAP}

def repl(mo):
    h = mo.group(1).lower()
    if h in MAP:
        counts[h] += 1
        return "#" + MAP[h]
    return mo.group(0)

body2 = re.sub(r"#([0-9a-fA-F]{6})\b", repl, body)

total = sum(counts.values())
print("替换明细：")
for k, v in counts.items():
    if v:
        print(f"  #{k} -> #{MAP[k]}  x{v}")
print("总替换:", total)

# 括号配平校验
if body2.count("{") != body2.count("}") or (head + body2).count("{") != (head + body2).count("}"):
    print("FATAL: 花括号不配平，放弃写回")
    sys.exit(2)

if "--c-primary-soft" not in head:
    print("FATAL: :root 派生变量缺失，放弃写回")
    sys.exit(3)

CSS.write_text(head + body2, encoding="utf-8")
print("已写回，花括号配平:", (head + body2).count("{"), (head + body2).count("}"))
