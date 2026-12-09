# -*- coding: utf-8 -*-
"""v139 修项单测：ICS 时区/单次事件/坏日期、更新镜像回退。纯逻辑，不开窗口。"""
import io
import json
import urllib.error
from unittest import mock

import schedule_import as s
import main as m

ICS = "\r\n".join([
    "BEGIN:VCALENDAR",
    "BEGIN:VEVENT",
    "SUMMARY:算法分析",
    "DTSTART:20260301T010000Z",
    "DTEND:20260301T023000Z",
    "LOCATION:教三 401",
    "END:VEVENT",
    "BEGIN:VEVENT",
    "SUMMARY:坏日期那条",
    "DTSTART:20260231T090000",
    "END:VEVENT",
    "BEGIN:VEVENT",
    "SUMMARY:每周讨论",
    "DTSTART:20260302T140000",
    "DTEND:20260302T160000",
    "RRULE:FREQ=WEEKLY",
    "END:VEVENT",
    "BEGIN:VEVENT",
    "SUMMARY:一次讲座",
    "DTSTART:20260305T190000",
    "DTEND:20260305T203000",
    "END:VEVENT",
    "END:VCALENDAR",
    "",
])

rep = {}
rows = s.parse_ics(ICS, rep)
by = {r["name"]: r for r in rows}

# ① UTC 01:00 → 东八区 09:00，结束时间也跟着换算
a = by["算法分析"]
assert a["start"] == "09:00", a
assert a["end"] == "10:30", a
# ② 单次事件：钉住当天，不按每周铺开
assert a["onlyDate"] == "2026-03-01", a
assert a["weeks"] == [], a
assert a["day"] == 7, a            # 2026-03-01 是周日
# ③ 每周重复的仍按课表来
w = by["每周讨论"]
assert "onlyDate" not in w and w["weeks"] == [], w
assert w["start"] == "14:00" and w["day"] == 1, w
# ④ 坏日期只跳自己，不连坐
j = by["一次讲座"]
assert j["onlyDate"] == "2026-03-05" and j["start"] == "19:00", j
assert len(rows) == 3, rows
assert any("日期不合法" in x["why"] for x in rep["skipped"]), rep

# ⑤ 整批导入入口：有坏条目也照样出结果
rows2, err, rep2 = s.import_schedule(ICS)
assert err is None and len(rows2) == 3, (rows2, err)
assert rep2["events"] == 4 and len(rep2["skipped"]) == 1, rep2


def fake_urlopen(payload):
    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def _open(req, timeout=None):
        url = getattr(req, "full_url", str(req))
        if "raw.githubusercontent" in url:
            raise urllib.error.URLError("模拟：这条镜像不通")
        return Resp(json.dumps(payload).encode("utf-8"))
    return _open


app = m.Api()
RAW = "https://raw.githubusercontent.com/u/r/main/version.json"

# ⑥ 镜像回退：第一条不通，要换 jsDelivr 读清单
with mock.patch("urllib.request.urlopen", fake_urlopen({"version": "v999", "notes": "新"})):
    r = app.update_probe(RAW)
assert r.get("ok") and r.get("version") == "v999", r
assert r.get("src") == "jsdelivr", r

# ⑦ 下载清单同样要回退（版本相同 → 只读清单，不下载）
with mock.patch("urllib.request.urlopen", fake_urlopen({"version": m.APP_VERSION})):
    r2 = app.update_manifest(RAW)
assert r2.get("ok") and r2.get("upToDate") is True, r2

print("V139 FIX TEST OK", [(x["name"], x["start"], x.get("onlyDate", "")) for x in rows])
