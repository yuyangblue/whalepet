# -*- coding: utf-8 -*-
"""v215 后台中断提示降噪 离线自检。

不联网、不启动窗口：用临时 APPDATA 目录直接驱动 main.Api 的 bg 台账方法，
并对前端 bgBoot 源码做断言。

覆盖：
  1. 超过 2 小时 / 跨天的 interrupted、error 在加载时收口为 expired，启动不再问。
  2. 近期中断可被 bg_boot_take 领取，领取即落 bootPromptedAt；再次领取为空（只问一次）。
  3. _bg_start 开启新一轮尝试时清除 bootPromptedAt，重跑后再中断允许再问。
  4. 前端改为调用 bg_boot_take、多条合并；缓存号与版本号已递增。
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
MAIN = ROOT / "main.py"
APPJS = ROOT / "app.js"
INDEX = ROOT / "index.html"


def load_main():
    spec = importlib.util.spec_from_file_location("whale_main_v215", MAIN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def dt_ms(y, mo, d, h, mi=0):
    return int(time.mktime((y, mo, d, h, mi, 0, 0, 0, -1)) * 1000)


def make_api(main_mod):
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="whale_v215_"))
    # _bg_runs_file 调用的是模块级 _app_dir()，必须 patch 模块 globals，
    # 只在实例上挂同名属性不会生效。
    main_mod._app_dir = lambda: tmp
    api = main_mod.Api.__new__(main_mod.Api)
    api._bg_cache = None
    return api, tmp


def seed(tmp, rows):
    (tmp / "bg_runs.json").write_text(json.dumps(rows, ensure_ascii=False), "utf-8")


def main():
    mod = load_main()
    api, tmp = make_api(mod)

    now = int(time.time() * 1000)
    h = 3600 * 1000

    # --- 1. 过期收口：3 天前的 interrupted、3 小时前的 error 都变 expired ---
    seed(tmp, [
        {"run_id": "old-int", "title": "主动想了一下", "status": "interrupted",
         "started": now - 3 * 24 * h, "attempts": []},
        {"run_id": "old-err", "title": "QQ 值守", "status": "error",
         "started": now - 3 * h, "ended": now - 3 * h + 2000, "attempts": []},
        {"run_id": "fresh-int", "title": "主动想了一下", "status": "interrupted",
         "started": now - 10 * 60 * 1000, "attempts": []},
    ])
    api._bg_cache = None
    runs = {r["run_id"]: r for r in api._bg_load()}
    assert runs["old-int"]["status"] == "expired", runs["old-int"]["status"]
    assert runs["old-err"]["status"] == "expired", runs["old-err"]["status"]
    assert runs["fresh-int"]["status"] == "interrupted"
    # 已落盘，重启后仍是 expired
    on_disk = {r["run_id"]: r for r in json.loads((tmp / "bg_runs.json").read_text("utf-8"))}
    assert on_disk["old-int"]["status"] == "expired"

    # --- 2. 领取幂等：第一次拿到 fresh-int 并标记，第二次为空 ---
    res1 = api.bg_boot_take(3)
    ids1 = [r["run_id"] for r in res1["rows"]]
    assert ids1 == ["fresh-int"], ids1
    assert res1["count"] == 1
    marked = next(r for r in api._bg_load() if r["run_id"] == "fresh-int")
    assert marked.get("bootPromptedAt"), "领取后必须落 bootPromptedAt"
    res2 = api.bg_boot_take(3)
    assert res2["rows"] == [] and res2["count"] == 0, "同一中断只能问一次"

    # --- 3. 重跑开启新尝试后清除询问标记，再次中断可重新领取 ---
    rid, rec = api._bg_begin("fresh-int", "主动想了一下")
    api._bg_start(rec)
    assert "bootPromptedAt" not in rec, "新一轮运行必须清除旧的 bootPromptedAt"
    # 模拟这次运行又在进程退出时被兜底标中断
    rec["status"] = "interrupted"
    api._bg_save()
    res3 = api.bg_boot_take(3)
    assert [r["run_id"] for r in res3["rows"]] == ["fresh-int"], "重跑后再中断应允许再问"

    # --- 4. 跨天判定（构造相隔 1 小时但跨自然日的固定时刻） ---
    stale_cross_day = api._bg_stale(
        {"started": dt_ms(2026, 12, 16, 23, 30)}, now_ms=dt_ms(2026, 12, 17, 0, 30))
    assert stale_cross_day is True, "跨天即使不足 2 小时也应过期"
    fresh_same_day = api._bg_stale(
        {"started": dt_ms(2026, 12, 17, 11, 30)}, now_ms=dt_ms(2026, 12, 17, 12, 0))
    assert fresh_same_day is False, "当天半小时内不应过期"
    no_time = api._bg_stale({}, now_ms=now)
    assert no_time is True, "没有任何时间字段的记录按过期处理"

    # --- 5. 前端 / 版本 / 缓存号源码断言 ---
    appjs = APPJS.read_text("utf-8")
    idx = appjs.find("function bgBoot()")
    assert idx >= 0
    body = appjs[idx:idx + 2200]
    assert "bg_boot_take" in body, "bgBoot 必须走领取接口"
    assert "bg_runs" not in body, "bgBoot 不应再用全量 bg_runs 自行过滤（会重复询问）"
    assert "个后台任务没跑完" in body, "多条中断应合并成一条汇总"

    index_html = INDEX.read_text("utf-8")
    import re as _re
    _b = _re.search(r"app\.js\?b=(\d+)", index_html)
    assert _b and int(_b.group(1)) >= 294, "app.js 缓存号应至少为 294"

    main_src = MAIN.read_text("utf-8")
    import re as _re2
    _ver = _re2.search(r"APP_VERSION = 'v(\d+)'", main_src)
    assert _ver and int(_ver.group(1)) >= 215
    assert "def bg_boot_take" in main_src
    assert "BG_BOOT_ASK_TTL_MS" in main_src
    assert "bootPromptedAt" in main_src and "'expired'" in main_src

    print("V215_BG_BOOT_CHECK_OK")


if __name__ == "__main__":
    main()
