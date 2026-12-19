# -*- coding: utf-8 -*-
"""v208 token 收敛前的只读量化分析（不改文件）。

输出：
1) :root 变量定义与其在声明中的引用次数（找高杠杆旧语义变量）；
2) 高频硬编码 hex（区分是否与某个 token 同值）；
3) font-size / border-radius / 间距 与总表阶梯的匹配分布。
"""
import re, collections, sys
from pathlib import Path

CSS = Path(__file__).resolve().parents[1] / "style.css"
s = CSS.read_text(encoding="utf-8")

# 抓第一个（也是唯一）:root 块
m = re.search(r":root\{(.*?)\n\}", s, re.S)
root_body = m.group(1) if m else ""
var_defs = dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", root_body))

# 去注释、去 :root 块，得到业务声明区
body = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
if m:
    body = body[:m.start()] + body[m.end():]

print("=== :root 变量数:", len(var_defs), "===")
var_use = collections.Counter(re.findall(r"var\((--[\w-]+)", body))
print("\n-- 旧语义/颜色变量引用次数（被引用>=8，按次数排序）--")
for name, cnt in sorted(var_use.items(), key=lambda x: -x[1]):
    if cnt >= 8:
        val = var_defs.get(name, "?")
        print(f"{cnt:5d}  {name:22s} = {val[:48]}")

print("\n=== 高频硬编码 hex TOP 25（业务区，未走变量）===")
hexes = collections.Counter(h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}\b", body))
token_vals = {}
for n, v in var_defs.items():
    hm = re.search(r"#[0-9a-fA-F]{6}", v)
    if hm:
        token_vals[hm.group(0).lower()] = n
for h, c in hexes.most_common(25):
    same = token_vals.get(h)
    print(f"{c:5d}  {h}  {'== '+same if same else ''}")

print("\n=== font-size 分布 vs T1-T6 ===")
fs = collections.Counter(float(x) for x in re.findall(r"font-size:\s*([0-9.]+)px", body))
T = {22: "T1", 18: "T2", 15: "T3", 13: "T4", 12: "T5", 11: "T6"}
exact = sum(c for v, c in fs.items() if v in T)
total = sum(fs.values())
print(f"总 {total} 处；恰好落在 6 级阶梯 {exact} 处 ({exact*100//total}%)")
for v, c in sorted(fs.items(), key=lambda x: -x[1])[:14]:
    print(f"{c:5d}  {v:g}px  {T.get(v,'')}")

print("\n=== border-radius 分布 vs 10/16/22 ===")
rd = collections.Counter(float(x) for x in re.findall(r"border-radius:\s*([0-9.]+)px", body))
R = {10: "r-sm", 16: "r-card", 22: "r-panel"}
exact_r = sum(c for v, c in rd.items() if v in R)
total_r = sum(rd.values())
print(f"总 {total_r} 处；恰好三档 {exact_r} 处 ({exact_r*100//max(total_r,1)}%)")
for v, c in sorted(rd.items(), key=lambda x: -x[1])[:14]:
    print(f"{c:5d}  {v:g}px  {R.get(v,'')}")

print("\n=== 间距属性中 4pt 栅格命中（margin/padding/gap 单值 px）===")
SP = {4, 8, 12, 16, 24, 32}
sp_hit = sp_all = 0
for prop, val in re.findall(r"(margin|padding|gap|row-gap|column-gap)\s*:\s*([^;{}]+);", body):
    for num in re.findall(r"(?<![\w.])([0-9.]+)px", val):
        try:
            f = float(num)
        except ValueError:
            continue
        sp_all += 1
        if f in SP:
            sp_hit += 1
print(f"间距数值 {sp_all} 个；落在 4/8/12/16/24/32 为 {sp_hit} ({sp_hit*100//max(sp_all,1)}%)")
