# -*- coding: utf-8 -*-
"""v238：手动粘贴 JSON / ICS 的解析预览链路回归（Api.import_schedule）。"""
import json

import main as m

ICS = "\r\n".join([
    "BEGIN:VCALENDAR",
    "BEGIN:VEVENT",
    "SUMMARY:算法分析",
    "DTSTART:20260301T010000Z",
    "DTEND:20260301T023000Z",
    "LOCATION:教三 401",
    "END:VEVENT",
    "END:VCALENDAR",
    "",
])

# 正方 kbList 风格：最小可识别载荷
JSON_KB = json.dumps({"kbList": [
    {"name": "高等数学", "day": "星期一", "period": "1-2", "weeks": "1-16", "place": "教五 201"}
]}, ensure_ascii=False)


def api():
    return object.__new__(m.Api)


def test_import_schedule_ics():
    r = api().import_schedule(ICS)
    assert r["ok"] is True, r
    assert len(r["courses"]) >= 1
    assert r["courses"][0]["name"] == "算法分析"


def test_import_schedule_json():
    r = api().import_schedule(JSON_KB)
    assert r["ok"] is True, r
    assert any(c.get("name") == "高等数学" for c in r["courses"])


def test_import_schedule_bad_input_reports_error():
    r = api().import_schedule("这不是课表")
    assert r["ok"] is False and r.get("err")
