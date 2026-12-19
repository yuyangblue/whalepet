# -*- coding: utf-8 -*-
"""v211 Agent 接线离线自检（隔离 APPDATA，不弹窗、不起 webview、不碰真实教务）。

覆盖：
- 6 个新工具 schema 齐全，且按风险分到 backend / learn_confirm / host 确认门；
- TOOL_ALWAYS 常驻；确认卡人话描述；
- _learn_apply_op 对 day_log 字段白名单透传（study_min/topics/mode/day/note）；
- day_report 分发到 domain service 并透传 scope/day；
- jwgl_status 无登录窗时优雅返回 dict（不真正起 GUI）；
- open_big 几何纯函数：80% 规则、上下限、居中、收进工作区。
落库/去重/周报数值由 check_v211_domain.py 负责，这里不重复。
"""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_tmp = tempfile.mkdtemp(prefix="whale_v211_agent_")
os.environ["APPDATA"] = _tmp
os.environ["LOCALAPPDATA"] = _tmp

import main as M  # noqa: E402

BACKEND_FIVE = ["day_report", "jwgl_open", "jwgl_status", "jwgl_refresh", "jwgl_close"]


class FakeSvc:
    def __init__(self):
        self.calls = []

    def day_report(self, scope="week", day=None):
        self.calls.append((scope, day))
        return {"ok": True, "scope": scope, "start": "2026-12-14",
                "study_min": 180, "days": []}


def main():
    assert str(M.APP_VERSION).startswith("v2"), M.APP_VERSION
    api = M.Api()

    schema_names = {(t.get("function") or {}).get("name") for t in M.AGENT_TOOLS}
    for n in ["day_log"] + BACKEND_FIVE:
        assert n in schema_names, "AGENT_TOOLS 缺 %s" % n
    print("[1] 6 个新工具均在 AGENT_TOOLS schema")

    for n in BACKEND_FIVE:
        assert n in M.Api.BACKEND_TOOLS, "BACKEND_TOOLS 缺 %s" % n
        route = api._tool_router.resolve(n)
        assert route.scope == "backend", "%s scope=%s" % (n, route.scope)
    print("[2] day_report/jwgl 四件均在 BACKEND 且路由 backend")

    assert "day_log" in M.Api.LEARN_CONFIRM, "day_log 应走学习确认卡"
    assert "day_log" not in M.Api.BACKEND_TOOLS
    assert "jwgl_open" in M.Api.HOST_CONFIRM, "jwgl_open 应走本机确认门"
    for n in ["day_log", "day_report", "jwgl_open", "jwgl_status",
              "jwgl_refresh", "jwgl_close"]:
        assert n in M.TOOL_ALWAYS, "TOOL_ALWAYS 缺 %s" % n
    print("[3] 审批分级与常驻工具集合正确")

    d = api._learn_desc("day_log", {"study_min": 180, "topics": ["离散", "图论"]})
    assert "180" in d and "离散" in d, d
    hd = api._host_action_desc("jwgl_open", {})
    assert "教务" in hd or "登录" in hd, hd
    print("[4] 确认卡描述：%s / %s" % (d, hd))

    # day_log 字段白名单：捕获 learn_apply 入参，不依赖 domain.db
    captured = {}

    def fake_learn_apply(op):
        captured.update(op)
        return {"ok": True, "id": "d1"}

    api.learn_apply = fake_learn_apply
    r = api._learn_apply_op("day_log", {
        "study_min": 180, "play_min": 30, "topics": ["离散"],
        "note": "图论开了头", "mode": "add", "day": "2026-12-16",
        "evil": "应被白名单丢弃",
    }, "oid-v211-1")
    assert r.get("ok"), r
    assert captured.get("kind") == "day_log"
    assert captured.get("study_min") == 180 and captured.get("play_min") == 30
    assert captured.get("topics") == ["离散"] and captured.get("mode") == "add"
    assert captured.get("day") == "2026-12-16" and "图论" in captured.get("note", "")
    assert "evil" not in captured, "非白名单字段透传：%r" % captured
    print("[5] _learn_apply_op 仅透传 daylog 白名单字段")

    # day_report 分发到 service（fake）
    svc = FakeSvc()
    api._dsvc = svc
    rep = api._tool_backend("day_report", {"scope": "day", "day": "2026-12-16"})
    assert rep.get("ok") and rep.get("study_min") == 180 and rep.get("scope") == "day", rep
    assert svc.calls and svc.calls[0] == ("day", "2026-12-16"), svc.calls
    print("[6] day_report 分发并透传 scope/day")

    # jwgl_status 无窗口也应安全返回（不弹窗）
    st = api._tool_backend("jwgl_status", {})
    assert isinstance(st, dict), st
    cl = api._tool_backend("jwgl_close", {})
    assert isinstance(cl, dict), cl
    print("[7] jwgl_status/close 无登录窗时优雅返回：%s" % str(st)[:80])

    # 几何：标准 1080p 工作区（逻辑）
    wa = {"x": 0.0, "y": 0.0, "w": 1920.0, "h": 1040.0}
    x, y, w, h = M.big_window_rect(wa)
    assert 900 <= w <= 1180 and 640 <= h <= 860, (w, h)
    assert abs((x + w / 2) - wa["w"] / 2) <= 1 and abs((y + h / 2) - wa["h"] / 2) <= 1, (x, y)
    assert x >= 0 and y >= 0 and x + w <= wa["w"] and y + h <= wa["h"], (x, y, w, h)
    # 小屏：收进工作区，不超出
    small = {"x": 100.0, "y": 40.0, "w": 800.0, "h": 600.0}
    x2, y2, w2, h2 = M.big_window_rect(small)
    assert x2 >= 100 and y2 >= 40 and x2 + w2 <= 900 and y2 + h2 <= 640, (x2, y2, w2, h2)
    # 取屏 helper 永远回 dict
    wa0 = M.monitor_workarea_near(None)
    assert all(k in wa0 for k in ("x", "y", "w", "h")) and wa0["w"] > 0
    print("[8] open_big 几何居中/上下限/小屏收敛正确：%dx%d @%d,%d" % (w, h, x, y))

    print("V211_AGENT_CHECK_OK")


if __name__ == "__main__":
    main()
