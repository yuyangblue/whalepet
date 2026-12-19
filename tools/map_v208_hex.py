# -*- coding: utf-8 -*-
"""列出 style.css 中候选旧青蓝色族分别落在哪些选择器/属性（只读）。"""
import re
from pathlib import Path

s = (Path(__file__).resolve().parents[1] / "style.css").read_text(encoding="utf-8")
s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)

CANDS = [
    "1f566c", "285f86", "1f6187", "3e6e85", "40607a", "31465c", "223653", "1c3149", "243447",
    "286a84", "5c9fbf", "5e9fbf", "6bb5ce", "7c93a4", "7c8a99", "8a97a5", "93a1ac",
    "e5f0f5", "cfe2ec", "c9dee8", "dce5ed", "dce5ea", "dce5ee",
]

# 拆规则（保留选择器文本）
rules = []
for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", s):
    sel = " ".join(m.group(1).split())[-110:]
    body = m.group(2)
    rules.append((sel, body))

for h in CANDS:
    hits = []
    for sel, body in rules:
        for pm in re.finditer(r"([\w-]+)\s*:\s*([^;}]*#" + h + r"[^;}]*);", body, re.I):
            hits.append((sel, pm.group(1), " ".join(pm.group(2).split())[:70]))
    if not hits:
        continue
    print(f"\n### #{h}  ({len(hits)} 处)")
    for sel, prop, val in hits[:10]:
        print(f"  {prop:16s} {val:70s}  <= {sel}")
    if len(hits) > 10:
        print(f"  ... 另 {len(hits)-10} 处")
