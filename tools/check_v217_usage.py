# -*- coding: utf-8 -*-
"""v217 用量周统计 / 流式 usage 提取 / focus 空引用 离线自检。"""
from __future__ import annotations

import datetime
import importlib
import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

main = importlib.import_module("main")

APPJS = (ROOT / "app.js").read_text("utf-8")
INDEX = (ROOT / "index.html").read_text("utf-8")
MAIN_SRC = (ROOT / "main.py").read_text("utf-8")


def _day(offset):
    return (datetime.date.today() - datetime.timedelta(days=offset)).isoformat()


def test_week_window(tmp: pathlib.Path):
    usage_file = tmp / "usage.json"
    payload = {"days": {
        _day(0): {"prompt": 100, "completion": 10, "total": 110, "calls": 1, "cost": 0.0},
        _day(3): {"prompt": 200, "completion": 20, "total": 220, "calls": 2, "cost": 0.0},
        _day(6): {"prompt": 300, "completion": 30, "total": 330, "calls": 3, "cost": 0.0},
        # 7 天前不在“近 7 个自然日（今天+前 6 天）”窗口内
        _day(7): {"prompt": 999, "completion": 99, "total": 1098, "calls": 9, "cost": 0.0},
        _day(20): {"prompt": 888, "completion": 88, "total": 976, "calls": 8, "cost": 0.0},
    }}
    usage_file.write_text(json.dumps(payload), encoding="utf-8")
    old = main.USAGE_FILE
    main.USAGE_FILE = usage_file
    try:
        s = main._usage_summary()
    finally:
        main.USAGE_FILE = old

    assert s["weekStart"] == _day(6) and s["weekEnd"] == _day(0)
    w = s["week"]
    assert w["total"] == 110 + 220 + 330, w
    assert w["prompt"] == 600 and w["completion"] == 60
    assert w["calls"] == 6
    # 逐日明细仍保留 30 天窗口内全部日期，周合计与列表是两个口径
    assert len(s["days"]) == 5
    print("[1] 近 7 天区间边界与合计正确")


def test_empty_week(tmp: pathlib.Path):
    usage_file = tmp / "empty.json"
    old = main.USAGE_FILE
    main.USAGE_FILE = usage_file
    try:
        s = main._usage_summary()
        assert s["week"]["total"] == 0 and s["week"]["calls"] == 0
        assert s["weekStart"] == _day(6)
    finally:
        main.USAGE_FILE = old
    print("[2] 无记录时周合计为零")


def test_record_today_aggregates(tmp: pathlib.Path):
    usage_file = tmp / "record.json"
    old = main.USAGE_FILE
    main.USAGE_FILE = usage_file
    try:
        r1 = main._usage_record({"prompt_tokens": 100, "completion_tokens": 5,
                                 "total_tokens": 105}, "unknown-model")
        assert r1["total"] == 105 and r1["calls"] == 1
        r2 = main._usage_record({"prompt_tokens": 50, "completion_tokens": 2,
                                 "total_tokens": 52}, "unknown-model")
        assert r2["total"] == 157 and r2["calls"] == 2
        # 全 0 usage 不新增调用次数
        before = r2["calls"]
        r3 = main._usage_record({}, "unknown-model")
        assert r3["calls"] == before
        saved = json.loads(usage_file.read_text("utf-8"))
        assert _day(0) in saved["days"]
    finally:
        main.USAGE_FILE = old
    print("[3] 流式 usage 落账累加、空包不计数")


def test_stream_usage_merge():
    h = {}
    # 末包：choices 为空，usage 是整轮总量
    main._merge_stream_usage(h, {"choices": [], "usage": {
        "prompt_tokens": 1234, "completion_tokens": 56, "total_tokens": 1290}})
    assert h.get("total_tokens") == 1290
    # 普通增量包没有 usage，不能清空已有值
    main._merge_stream_usage(h, {"choices": [{"delta": {"content": "hi"}}]})
    assert h.get("total_tokens") == 1290
    # 非 dict 安全
    main._merge_stream_usage(h, None)
    assert h.get("total_tokens") == 1290
    print("[4] SSE usage 提取不会被空 choices 跳过或被普通包覆盖")


def test_wiring():
    import re as _re_ver
    _vm = _re_ver.search(r"APP_VERSION = 'v(\d+)'", MAIN_SRC)
    assert _vm and int(_vm.group(1)) >= 217
    assert "'include_usage': True" in MAIN_SRC
    worker = MAIN_SRC[MAIN_SRC.find("def _stream_worker"):MAIN_SRC.find("def agent_chat")]
    assert "_merge_stream_usage" in worker and "_usage_record" in worker
    assert "__usageTick" in worker, "流式记账后要推送小牌刷新"
    # 周合计字段
    assert "'weekStart'" in MAIN_SRC and "近 7 个自然日" in MAIN_SRC

    assert "近 7 天合计" in APPJS
    assert "refreshUsageFromApi" in APPJS
    # 每次展开弹窗都重新拉取（bindUsage 整体切片，函数定义在点击绑定之前）
    bind_body = APPJS[APPJS.find("function bindUsage"):APPJS.find("window.__usageTick")]
    assert "refreshUsageFromApi()" in bind_body
    # gotoAdd 空引用保护：不能再裸 $('tdText').focus()
    assert "$('tdText').focus()" not in APPJS
    assert "tdInput" in APPJS and ".focus()" in APPJS

    import re
    m = re.search(r"app\.js\?b=(\d+)", INDEX)
    assert m and int(m.group(1)) >= 296
    print("[5] 前后端接线与缓存号正确")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        p = pathlib.Path(td)
        test_week_window(p)
        test_empty_week(p)
        test_record_today_aggregates(p)
    test_stream_usage_merge()
    test_wiring()
    print("V217_USAGE_CHECK_OK")
