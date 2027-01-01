# -*- coding: utf-8 -*-
from conftest import make_op
from domain.domain_service import today_key

def test_checkin_mark_same_day_idempotent(domain_service):
    added = domain_service.apply(make_op("checkin_add", name="背单词"))
    assert added["ok"] is True, added
    cid = added["data"]["id"]

    first = domain_service.apply(make_op("checkin_mark", id=cid))
    assert first["ok"] is True, first
    assert first.get("already") is not True

    second = domain_service.apply(make_op("checkin_mark", keyword="背单词"))
    assert second["ok"] is True
    assert second.get("already") is True

    tasks = domain_service._list("checkin_tasks")
    assert len(tasks) == 1
    assert tasks[0]["days"].get(today_key()) is True

    merged = domain_service.store.read_domain("checkins", {})
    assert merged.get(today_key()) is True


def test_checkin_plan_steps_flow(domain_service):
    today = today_key()
    added = domain_service.apply(make_op("checkin_add", name="背单词", plan=["背 50 个新词", "复习错题 20 道"]))
    assert added["ok"] is True, added
    cid = added["data"]["id"]
    tasks = domain_service._list("checkin_tasks")
    plan = tasks[0]["plan"]
    assert [p["text"] for p in plan] == ["背 50 个新词", "复习错题 20 道"]
    assert all(p["id"].startswith("st") for p in plan)

    # 勾第一步：还不算当天已打卡
    r1 = domain_service.apply(make_op("checkin_step", id=cid, step_index=0))
    assert r1["ok"] is True and r1["data"]["dayDone"] is False, r1
    assert r1["data"]["steps_done"] == [plan[0]["id"]]
    assert domain_service._list("checkin_tasks")[0]["days"].get(today) is None

    # 勾第二步：全部完成自动打卡
    r2 = domain_service.apply(make_op("checkin_step", keyword="背单词", step_id=plan[1]["id"]))
    assert r2["ok"] is True and r2["data"]["dayDone"] is True, r2
    t = domain_service._list("checkin_tasks")[0]
    assert t["days"].get(today) is True
    assert domain_service.store.read_domain("checkins", {}).get(today) is True

    # 取消第二步：当天打卡随之撤销
    r3 = domain_service.apply(make_op("checkin_step", id=cid, step_id=plan[1]["id"], done=False))
    assert r3["ok"] is True and r3["data"]["dayDone"] is False
    t = domain_service._list("checkin_tasks")[0]
    assert t["days"].get(today) is None
    assert t["planDays"].get(today) == [plan[0]["id"]]

    # 直接打卡（如列表上的一键打卡）：视为完成全部步骤
    m = domain_service.apply(make_op("checkin_mark", id=cid))
    assert m["ok"] is True
    t = domain_service._list("checkin_tasks")[0]
    assert t["days"].get(today) is True
    assert t["planDays"].get(today) == [plan[0]["id"], plan[1]["id"]]

    # 取消当天打卡：步骤进度一并清掉
    m2 = domain_service.apply(make_op("checkin_mark", id=cid, done=False))
    assert m2["ok"] is True
    t = domain_service._list("checkin_tasks")[0]
    assert t["days"].get(today) is None and today not in (t.get("planDays") or {})

    # 改计划：保留第一步 id，删掉第二步改成新步骤；已勾选里被删步骤自动清掉
    domain_service.apply(make_op("checkin_step", id=cid, step_index=0))
    new_plan = domain_service.apply(make_op(
        "checkin_plan", id=cid,
        plan=[{"id": plan[0]["id"], "text": "背 100 个词"}, "整理语法笔记"]))
    assert new_plan["ok"] is True, new_plan
    t = domain_service._list("checkin_tasks")[0]
    assert [p["text"] for p in t["plan"]] == ["背 100 个词", "整理语法笔记"]
    assert t["plan"][0]["id"] == plan[0]["id"]
    assert t["planDays"].get(today) == [plan[0]["id"]]

    # 没有计划的任务走按步骤打卡会报错
    plain = domain_service.apply(make_op("checkin_add", name="喝水"))
    r = domain_service.apply(make_op("checkin_step", id=plain["data"]["id"], step_index=0))
    assert r["ok"] is False and r["code"] == "E_NO_PLAN"

    # 存储里 plan / planDays 都落盘了
    row = next(x for x in domain_service._list("checkin_tasks") if x.get("id") == cid)
    assert row["plan"][1]["text"] == "整理语法笔记"
    assert row["planDays"][today] == [plan[0]["id"]]
