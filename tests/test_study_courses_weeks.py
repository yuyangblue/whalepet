# -*- coding: utf-8 -*-
"""v261：课表周次（按第 1 周 + 课程 weeks/rawWeek 过滤）与 AI 周次写入。"""
import json
from datetime import date

from domain.domain_service import DomainService

from domain.domain_store import DomainStore
from domain.study_hub import _week_of_day
from domain import study_hub
from app import study_platform

def _svc(tmp_path, shared):
    store = DomainStore(tmp_path / "domain.db", data_path=tmp_path / "data.json")
    return DomainService(store, data_provider=lambda: shared)


def test_week_of_day_math():
    assert _week_of_day("2026-09-07", "2026-09-07") == 1
    assert _week_of_day("2026-09-07", "2026-12-23") == 16
    assert _week_of_day("", "2026-12-23") is None
    assert _week_of_day("bad", "2026-12-23") is None


def test_course_weeks_text_add_update_and_active_filter(tmp_path):
    shared = {"week1": "2026-09-07", "whuTerm": "2026-2027-1"}
    svc = _svc(tmp_path, shared)
    r = svc.apply({"op_id": "cw-add-1", "kind": "course_add", "name": "离散数学",
                   "day": 3, "start": "14:05", "end": "15:40",
                   "place": "A101", "rawWeek": "1-4周,6-8周"})
    assert r["ok"], r
    cid = r["data"]["id"]
    c = svc._list("courses")[0]
    assert c["weeks"] == [1, 2, 3, 4, 6, 7, 8], c
    assert c["rawWeek"] == "1-4周,6-8周"
    # 第 16 周（2026-12-23 周三）不上；第 3 周（2026-09-23 周三）要上
    assert not [x for x in svc._courses_on_date("2026-12-23") if x["name"] == "离散数学"]
    assert [x for x in svc._courses_on_date("2026-09-23") if x["name"] == "离散数学"]
    # 更新周次文本，rawWeek/weeks 一起重算
    r = svc.apply({"op_id": "cw-up-1", "kind": "course_update", "id": cid,
                   "rawWeek": "10-12周,16周"})
    assert r["ok"], r
    c = svc._list("courses")[0]
    assert c["weeks"] == [10, 11, 12, 16] and c["rawWeek"] == "10-12周,16周"
    assert [x for x in svc._courses_on_date("2026-12-23") if x["name"] == "离散数学"]
    # 不传周次时原值不动
    r = svc.apply({"op_id": "cw-up-2", "kind": "course_update", "id": cid, "place": "B202"})
    assert r["ok"] and svc._list("courses")[0]["weeks"] == [10, 11, 12, 16]
    # 直接传 weeks 数组也生成展示文本
    r = svc.apply({"op_id": "cw-add-2", "kind": "course_add", "name": "组会",
                   "day": 5, "start": "15:00", "weeks": [1, 2, 3]})
    assert r["ok"], r
    group = next(x for x in svc._list("courses") if x["name"] == "组会")
    assert group["weeks"] == [1, 2, 3] and group["rawWeek"] == "1-3周"


def test_full_state_exposes_week1_current_week_term_and_course_weeks(tmp_path):
    shared = {"week1": "2026-09-07", "whuTerm": "2026-2027-1"}
    svc = _svc(tmp_path, shared)
    svc.apply({"op_id": "fs-course", "kind": "course_add", "name": "概率论",
               "day": 4, "start": "09:50", "rawWeek": "1-3周,5-16周"})
    hub = study_hub.StudyHub(svc, tmp_path)
    st = hub.full_state()["state"]
    assert st["week1"] == "2026-09-07"
    assert st["term"] == "2026-2027-1"
    assert st["currentWeek"] == _week_of_day("2026-09-07", st["now"]["date"])
    c = next(x for x in st["courses"] if x["name"] == "概率论")
    assert c["weeks"] == [1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]
    assert c["rawWeek"] == "1-3周,5-16周"


def test_mcp_course_add_raw_week(tmp_path):
    shared = {"week1": "2026-09-07"}
    svc = _svc(tmp_path, shared)
    hub = study_hub.StudyHub(svc, tmp_path)
    tools = {t["name"]: t for t in study_hub.MCP_TOOLS}
    assert "rawWeek" in tools["study_course_add"]["inputSchema"]["properties"]
    assert "rawWeek" in tools["study_course_update"]["inputSchema"]["properties"]
    res = hub.mcp_call("study_course_add", {"name": "算法", "day": 1, "start": "08:00",
                                             "rawWeek": "1-8周"})
    assert res["ok"], res
    lst = hub.mcp_call("study_course_list", {})
    c = next(x for x in (lst.get("items") or lst.get("data") or []) if x.get("name") == "算法")
    assert c["weeks"] == [1, 2, 3, 4, 5, 6, 7, 8] and c["rawWeek"] == "1-8周"


def test_study_platform_reads_shared_data_for_week1(tmp_path):
    data = {"week1": "2026-09-07", "whuTerm": "2026-2027-1", "courses": []}
    (tmp_path / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    got = study_platform.read_shared_data(tmp_path)
    assert got["week1"] == "2026-09-07" and got["whuTerm"] == "2026-2027-1"
