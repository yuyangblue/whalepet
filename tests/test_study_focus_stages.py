# -*- coding: utf-8 -*-
"""v259：学习任务小阶段（完成记录）+ 关联任务的专注模式（计时/暂停/停止/反馈记录）。"""
import json
import time
from datetime import date

from conftest import make_op


def test_plan_stages_and_records_persist_through_update_and_shift(domain_service):
    r = domain_service.apply(make_op("review_add", subject="高数", chapter="积分",
                                      date="2026-12-25", note="看例题\n做课后题"))
    assert r["ok"], r
    pid = r["data"]["id"]
    bad = domain_service.apply(make_op("review_stage_add", id=pid, text="   "))
    assert bad["ok"] is False and bad.get("code") == "E_VALIDATION"

    s1 = domain_service.apply(make_op("review_stage_add", id=pid, text="看例题"))
    s2 = domain_service.apply(make_op("review_stage_add", id=pid, text="默写公式"))
    assert s1["ok"] and s2["ok"], (s1, s2)
    sid1 = s1["data"]["stage"]["id"]
    sid2 = s2["data"]["stage"]["id"]

    tog = domain_service.apply(make_op("review_stage_toggle", id=pid, stage_id=sid1))
    assert tog["ok"] and tog["data"]["done"] is True and tog["data"]["doneAt"], tog
    plan = next(x for x in domain_service.review_plans()["items"] if x["id"] == pid)
    assert plan["stageTotal"] == 2 and plan["stageDone"] == 1
    assert any(e["type"] == "stage_done" and e["stageId"] == sid1 for e in plan["records"])

    # 改字段、顺延日期都不能丢掉小阶段与记录
    up = domain_service.apply(make_op("review_update", id=pid, note="改过的备注"))
    assert up["ok"]
    plan = next(x for x in domain_service.review_plans()["items"] if x["id"] == pid)
    assert len(plan["stages"]) == 2 and plan["stages"][0]["done"] is True
    assert plan["stages"][0]["doneAt"] and any(e["type"] == "stage_done" for e in plan["records"])
    assert plan["note"] == "改过的备注"

    tod = date.today().isoformat()
    domain_service.apply(make_op("review_update", id=pid, date=tod))
    sh = domain_service.apply(make_op("review_shift", days=1, ids=[pid]))
    assert sh["ok"]
    plan = next(x for x in domain_service.review_plans()["items"] if x["id"] == pid)
    assert len(plan["stages"]) == 2 and plan["records"]

    undo = domain_service.apply(make_op("review_stage_toggle", id=pid, stage_id=sid1))
    assert undo["ok"] and undo["data"]["done"] is False and undo["data"]["doneAt"] == ""
    plan = next(x for x in domain_service.review_plans()["items"] if x["id"] == pid)
    assert any(e["type"] == "stage_undo" for e in plan["records"])
    dl = domain_service.apply(make_op("review_stage_delete", id=pid, stage_id=sid2))
    assert dl["ok"]
    plan = next(x for x in domain_service.review_plans()["items"] if x["id"] == pid)
    assert [s["id"] for s in plan["stages"]] == [sid1]
    miss = domain_service.apply(make_op("review_stage_toggle", id=pid, stage_id="nope"))
    assert miss["ok"] is False and miss.get("code") == "E_NOTFOUND"


def test_focus_bound_to_plan_records_elapsed_and_plan_log(domain_service):
    pid = domain_service.apply(make_op("review_add", subject="高数", chapter="积分",
                                        date=date.today().isoformat(), note="复习笔记"))["data"]["id"]
    stage = domain_service.apply(make_op("review_stage_add", id=pid, text="背公式"))["data"]["stage"]
    bad = domain_service.apply(make_op("focus_start", plan_id="nope", minutes=10))
    assert bad["ok"] is False and bad.get("code") == "E_NOTFOUND"

    st = domain_service.apply(make_op("focus_start", plan_id=pid, minutes=25))
    assert st["ok"], st
    assert st["planId"] == pid and st["kind"] == "plan"
    snap = domain_service.snapshot()
    live = snap["focus"]
    assert live["kind"] == "plan" and live["planId"] == pid and live["endsAt"] > 0
    assert live["minutes"] == 25 and live["totalSec"] == 1500

    # 专注中打勾小阶段：直接写进任务记录
    tg = domain_service.apply(make_op("review_stage_toggle", id=pid, stage_id=stage["id"]))
    assert tg["ok"] and tg["data"]["done"] is True

    time.sleep(1.1)
    # 暂停，等一会儿再结束：暂停时间不应计入专注时长
    p = domain_service.apply(make_op("focus_pause", at=live["at"]))
    assert p["ok"]
    snap = domain_service.snapshot()
    assert snap["focus"]["paused"] is True and snap["focus"]["status"] == "paused"
    time.sleep(1.1)
    end = domain_service.apply(make_op("focus_end", at=live["at"], feedback="状态不错，例题都会了"))
    assert end["ok"], end
    rec = end["rec"]
    assert rec["planId"] == pid and rec["kind"] == "plan"
    assert rec["recall"] == "状态不错，例题都会了"
    assert 1 <= rec["sec"] <= 3, rec

    plan = next(x for x in domain_service.review_plans()["items"] if x["id"] == pid)
    assert plan["stages"][0]["done"] is True and plan["stages"][0]["doneAt"]
    focus_recs = [e for e in plan["records"] if e["type"] == "focus"]
    assert focus_recs and focus_recs[-1]["text"] == "状态不错，例题都会了"
    assert focus_recs[-1]["sec"] == rec["sec"] and focus_recs[-1]["atMs"] == rec["at"]

    snap = domain_service.snapshot()
    assert snap["focus"] is None and snap["ended"] and snap["ended"]["kind"] == "plan"
    assert snap["focusRounds"] and snap["focusRounds"][0]["planId"] == pid
    assert snap["focusRounds"][0]["sec"] == rec["sec"]

    # 结束后补反馈（自动结束时走 focus_recall）：同步改到任务记录
    rc = domain_service.apply(make_op("focus_recall", at=rec["at"], text="补记一句"))
    assert rc["ok"] and rc["plan_sync"]["domain"] == "review_plans"
    plan = next(x for x in domain_service.review_plans()["items"] if x["id"] == pid)
    assert [e for e in plan["records"] if e["type"] == "focus"][-1]["text"] == "补记一句"

    dz = domain_service.apply(make_op("focus_decide", action="later", at=rec["at"]))
    assert dz["ok"] and domain_service.snapshot()["ended"] is None


def test_focus_decide_done_marks_plan_done_not_todos_or_reopen(domain_service):
    pid = domain_service.apply(make_op("review_add", subject="英语", chapter="单词",
                                        date=date.today().isoformat()))["data"]["id"]
    domain_service.apply(make_op("focus_start", plan_id=pid, minutes=5))
    live = domain_service.snapshot()["focus"]
    end = domain_service.apply(make_op("focus_end", at=live["at"]))
    assert end["ok"] and end["rec"]["planId"] == pid
    assert not domain_service._list("todos")
    assert not next(x for x in domain_service._list("review_plans") if x["id"] == pid)["done"]

    done = domain_service.apply(make_op("focus_decide", action="done", at=end["rec"]["at"]))
    assert done["ok"]
    plan = next(x for x in domain_service._list("review_plans") if x["id"] == pid)
    assert plan["done"] is True and plan["doneAt"]
    assert not domain_service._list("todos")
    assert domain_service.snapshot()["ended"] is None


def test_focus_free_still_ignores_plan_and_ended_feedback_flow(domain_service):
    r = domain_service.apply(make_op("focus_start", plan_id="whatever", free=True, minutes=1, text="[测试]"))
    assert r["ok"] and r["kind"] == "" and r["planId"] == ""
    live = domain_service.snapshot()["focus"]
    assert live["kind"] == "" and live["planId"] == ""
    end = domain_service.apply(make_op("focus_end", at=live["at"]))
    assert end["ok"] and end["rec"].get("kind", "") == "" and not end["rec"].get("planId")
    assert domain_service.snapshot()["focus"] is None


def test_focus_countup_pause_resume_stop_without_feedback(domain_service):
    pid = domain_service.apply(make_op("review_add", subject="高数", chapter="积分",
                                        date=date.today().isoformat()))["data"]["id"]
    st = domain_service.apply(make_op("focus_start", plan_id=pid, countup=True))
    assert st["ok"] and st["countup"] is True and st["minutes"] == 0 and st["planId"] == pid, st
    live = domain_service.snapshot()["focus"]
    assert live["countup"] is True and live["kind"] == "plan" and live["totalSec"] == 0
    assert live["startedAt"] > 0 and live["endsAt"] == 0

    time.sleep(1.2)
    live = domain_service.snapshot()["focus"]
    assert live["elapsedSec"] >= 1 and live["elapsedMs"] >= 900, live
    p = domain_service.apply(make_op("focus_pause", at=live["at"]))
    assert p["ok"] and p["countup"] is True and p["elapsedMs"] >= 900
    paused = domain_service.snapshot()["focus"]
    assert paused["paused"] is True and paused["countup"] is True
    frozen = paused["elapsedMs"]
    time.sleep(1.1)
    still = domain_service.snapshot()["focus"]
    assert still["elapsedMs"] == frozen, (frozen, still["elapsedMs"])
    assert still["elapsedSec"] == frozen // 1000

    r = domain_service.apply(make_op("focus_resume", at=live["at"]))
    assert r["ok"] and r["countup"] is True and r["elapsedMs"] == frozen
    time.sleep(1.1)
    end = domain_service.apply(make_op("focus_end", at=live["at"]))
    assert end["ok"] and end["rec"]["sec"] >= 2, end
    assert end["rec"].get("recall", "") == ""
    assert end["minutes"] == end["rec"]["min"]
    plan = next(x for x in domain_service.review_plans()["items"] if x["id"] == pid)
    f = [e for e in plan["records"] if e["type"] == "focus"][-1]
    assert f["sec"] == end["rec"]["sec"] and f["text"].startswith("专注 ")
    assert "反馈" not in f["text"] and ("秒" in f["text"] or "分钟" in f["text"])
    dz = domain_service.apply(make_op("focus_decide", action="later", at=end["rec"]["at"]))
    assert dz["ok"] and domain_service.snapshot()["ended"] is None


def test_mcp_and_rest_expose_stage_and_countup_fields(domain_service, tmp_path):
    import study_hub
    tools = {t["name"]: t for t in study_hub.MCP_TOOLS}
    for n in ("study_review_stage_add", "study_review_stage_toggle", "study_review_stage_delete"):
        assert n in tools
    assert "plan_id" in tools["study_focus_start"]["inputSchema"]["properties"]
    assert "countup" in tools["study_focus_start"]["inputSchema"]["properties"]
    assert "feedback" not in tools["study_focus_end"]["inputSchema"]["properties"]

    hub = study_hub.StudyHub(domain_service, tmp_path)
    tk = date.today().isoformat()
    # 新建任务时直接带小阶段
    pid = hub.mcp_call("study_review_add", {"subject": "物理", "chapter": "力学", "date": tk,
                                             "stages": ["受力分析", "画受力图"]})["data"]["id"]
    plan = next(x for x in hub.mcp_call("study_review_list", {})["items"] if x["id"] == pid)
    assert [s["text"] for s in plan["stages"]] == ["受力分析", "画受力图"]
    st = hub.mcp_call("study_review_stage_add", {"id": pid, "text": "列方程"})
    assert st["ok"], st
    sid = st["data"]["stage"]["id"]
    assert hub.mcp_call("study_review_stage_toggle", {"id": pid, "stage_id": sid})["ok"]

    fs = hub.mcp_call("study_focus_start", {"plan_id": pid, "countup": True})
    assert fs["ok"] and fs["planId"] == pid and fs["countup"] is True
    live = hub.mcp_call("study_focus_status", {})["focus"]
    assert live["planId"] == pid and live["kind"] == "plan" and live["countup"] is True
    fe = hub.mcp_call("study_focus_end", {})
    assert fe["ok"] and fe["rec"].get("planId") == pid and fe["rec"].get("recall", "") == ""
    hub.mcp_call("study_focus_decide", {"action": "later", "at": fe["rec"]["at"]})

    h = {"X-Study-Token": hub.token}
    # REST 便捷小阶段写入（省略 op_id 也能用）
    code, _, body = hub.handle("POST", "/api/study/review/stage_add",
                               headers=h, body=json.dumps({"id": pid, "text": "检查单位"}).encode("utf-8"))
    add = json.loads(body)
    assert code == 200 and add["ok"] and add["data"]["stage"]["text"] == "检查单位"
    new_sid = add["data"]["stage"]["id"]
    code, _, body = hub.handle("POST", "/api/study/review/stage_toggle",
                               headers=h, body=json.dumps({"id": pid, "stage_id": new_sid, "done": True}).encode("utf-8"))
    tg = json.loads(body)
    assert code == 200 and tg["ok"] and tg["data"]["done"] is True and tg["data"]["doneAt"]
    code, _, body = hub.handle("POST", "/api/study/review/stage_delete",
                               headers=h, body=json.dumps({"id": pid, "stage_id": new_sid}).encode("utf-8"))
    assert code == 200 and json.loads(body)["ok"]

    code, _, body = hub.handle("GET", "/api/study/review", headers=h)
    data = json.loads(body)
    assert code == 200 and data["ok"]
    plan = next(x for x in data["items"] if x["id"] == pid)
    assert len(plan["stages"]) == 3 and any(s["done"] for s in plan["stages"])
    assert any(e["type"] == "focus" for e in plan["records"])
    code, _, body = hub.handle("GET", "/api/study/focus", headers=h)
    fdata = json.loads(body)
    assert code == 200 and fdata["ok"] and "focusRounds" in fdata
    assert any(r["planId"] == pid for r in fdata["focusRounds"])


def test_builtin_ai_exposes_stage_tools_and_review_add_stages():
    import main
    tools = {t["function"]["name"]: t["function"] for t in main.AGENT_TOOLS}
    for n in ("review_stage_add", "review_stage_toggle", "review_stage_delete"):
        assert n in tools and n in main.Api.LEARN_TOOLS and n in main.Api.LEARN_CONFIRM
    assert "stages" in tools["review_add"]["parameters"]["properties"]
    assert "stages" in tools["review_plan_ai"]["parameters"]["properties"]["items"]["items"]["properties"]
    assert "stage_id" in tools["review_stage_toggle"]["parameters"]["properties"]
