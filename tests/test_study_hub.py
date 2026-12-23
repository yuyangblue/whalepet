# -*- coding: utf-8 -*-
"""v246 阶段 1：复习计划域 + 学习平台对外接口（本地 HTTP / MCP / 导入导出）。"""
import json

from conftest import make_op


def test_review_plan_add_update_done_delete_and_idempotent(domain_service):
    op = make_op("review_add", subject="高数", chapter="第三章 积分", date="2026-12-25",
                 note="重做课后题", priority=1)
    r = domain_service.apply(op)
    assert r["ok"] is True, r
    rid = r["data"]["id"]
    assert domain_service.apply(op).get("dedup") is True
    assert len(domain_service._list("review_plans")) == 1

    # 拖拽改日期
    u = domain_service.apply(make_op("review_update", id=rid, date="2026-12-27"))
    assert u["ok"] is True and u["data"]["item"]["date"] == "2026-12-27"

    d = domain_service.apply(make_op("review_done", id=rid, done=True))
    assert d["ok"] is True and d["data"]["done"] is True

    plans = domain_service.review_plans("2026-12-28")
    assert plans["doneCount"] == 1 and plans["dueCount"] == 0
    snap = domain_service.snapshot()
    assert "reviewPlans" in snap and snap["reviewPlans"]["doneCount"] == 1

    assert domain_service.apply(make_op("review_delete", id=rid))["ok"] is True
    assert domain_service._list("review_plans") == []


def test_review_plan_ai_batch_dedup(domain_service):
    items = [
        {"subject": "英语", "chapter": "Unit 3", "date": "2026-12-26"},
        {"subject": "高数", "chapter": "极限", "date": "2026-12-27"},
        {"subject": "英语", "chapter": "Unit 3", "date": "2026-12-26"},
        {"subject": "", "chapter": "", "date": "2026-12-26"},  # 非法跳过
    ]
    first = domain_service.apply(make_op("review_plan_ai", items=items))
    assert first["ok"] is True
    assert len(first["data"]["added"]) == 2 and first["data"]["skipped"] == 1
    # 同内容再来一次（不同 op_id）按 subject+chapter+date 去重，不重复追加
    again = domain_service.apply(make_op("review_plan_ai", items=items))
    assert again.get("already") is True and again["data"]["added"] == []
    assert len(domain_service._list("review_plans")) == 2


def test_review_plan_validation(domain_service):
    assert domain_service.apply(make_op("review_add", subject="", chapter="", date="2026-12-25"))["ok"] is False
    assert domain_service.apply(make_op("review_add", subject="高数", date="12/25"))["ok"] is False
    assert domain_service.apply(make_op("review_update", id="不存在", date="2026-12-25"))["ok"] is False


def test_study_hub_token_export_import_and_mcp(domain_service, tmp_path):
    import study_hub
    hub = study_hub.StudyHub(domain_service, tmp_path)
    assert hub.token and hub.token == study_hub.read_token(tmp_path)

    # 鉴权：无 token 401，带 token 200
    status, _, body = hub.handle("GET", "/api/study/snapshot")
    assert status == 401
    status, _, body = hub.handle("GET", "/api/study/snapshot",
                                 headers={"X-Study-Token": hub.token})
    assert status == 200 and json.loads(body)["ok"] is True

    # MCP initialize / tools/list / tools/call
    def mcp(req):
        return hub.handle("POST", "/mcp", json.dumps(req).encode("utf-8"),
                          headers={"X-Study-Token": hub.token})

    status, _, body = mcp({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    res = json.loads(body)["result"]
    names = {t["name"] for t in res["tools"]}
    assert status == 200 and "study_review_plan" in names and "study_import_plan" in names

    status, _, body = mcp({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                           "params": {"name": "study_review_plan",
                                      "arguments": {"items": [
                                          {"subject": "物理", "chapter": "力学", "date": "2026-12-29"}]}}})
    out = json.loads(body)["result"]
    assert out["isError"] is False
    assert json.loads(out["content"][0]["text"])["data"]["added"]

    # 导出 -> 再导入：幂等不重复
    status, _, body = hub.handle("GET", "/api/study/export",
                                 headers={"X-Study-Token": hub.token})
    plan = json.loads(body)["plan"]
    assert plan["format"] == study_hub.PLAN_FORMAT and len(plan["reviewPlans"]) == 1
    again = hub.import_plan(plan)
    assert again["ok"] is True and again["review"]["data"]["added"] == []
    assert len(domain_service._list("review_plans")) == 1

    # 重置 token 后旧的立即失效
    fresh = study_hub.rotate_token(tmp_path)
    assert fresh != hub.token
    assert hub.handle("GET", "/api/study/health", headers={"X-Study-Token": hub.token})[0] == 401


def test_full_state_has_all_six_modules_and_checkin_delete(domain_service, tmp_path):
    import study_hub
    from datetime import date
    tk = date.today().isoformat()
    hub = study_hub.StudyHub(domain_service, tmp_path)
    # 打卡 + 连续天数
    assert domain_service.apply(make_op("checkin_add", name="背单词"))["ok"]
    ck = domain_service._list("checkin_tasks")[0]
    assert domain_service.apply(make_op("checkin_mark", id=ck["id"]))["ok"]
    # 错题 / 课表 / 目标 / 倒数日
    domain_service.apply(make_op("mistake_add", subject="高数", text="极限算错", why="思路错"))
    domain_service.apply(make_op("course_add", name="高数", day=1, start="08:00", place="教三"))
    domain_service.apply(make_op("goal_add", title="期末复习", steps=["过一遍笔记"]))
    domain_service.apply(make_op("due_add", name="考试", date=tk))
    domain_service.apply(make_op("day_log", study_min=45, note="做题"))
    domain_service.apply(make_op("review_add", subject="高数", chapter="积分", date=tk))

    st = hub.full_state()
    assert st["ok"] is True
    s = st["state"]
    for key in ("reviewPlans", "todos", "checkinTasks", "mistakes", "courses", "goals", "dues", "daylog"):
        assert key in s, key
    assert s["checkinTasks"][0]["streak"] == 1 and s["checkinTasks"][0]["done"] is True
    assert s["mistakes"][0]["subject"] == "高数"
    assert s["courses"][0]["day"] == 1
    assert s["goals"][0]["totalSteps"] == 1
    assert tk in s["daylog"]
    assert s["reviewPlans"]["dueCount"] == 1

    # 删除打卡后同时从合并表清理
    assert domain_service.apply(make_op("checkin_delete", id=ck["id"]))["ok"]
    assert domain_service._list("checkin_tasks") == []
    assert hub.full_state()["state"]["checkinTasks"] == []


def test_study_hub_apply_and_import_plan(domain_service, tmp_path):
    import study_hub
    hub = study_hub.StudyHub(domain_service, tmp_path)
    h = {"X-Study-Token": hub.token}
    op = {"kind": "review_add", "op_id": "ext:test:1", "subject": "化学",
          "chapter": "有机", "date": "2026-12-30"}
    status, _, body = hub.handle("POST", "/api/study/apply", json.dumps(op).encode("utf-8"), headers=h)
    assert status == 200 and json.loads(body)["ok"] is True
    # 同一 op_id 重放幂等
    status, _, body = hub.handle("POST", "/api/study/apply", json.dumps(op).encode("utf-8"), headers=h)
    assert json.loads(body).get("dedup") is True

    plan = {"format": study_hub.PLAN_FORMAT,
            "reviewPlans": [{"subject": "生物", "chapter": "遗传", "date": "2026-12-31"}],
            "todos": [{"text": "整理错题", "done": False},
                      {"text": "已经完成的不用导入", "done": True}]}
    status, _, body = hub.handle("POST", "/api/study/import",
                                 json.dumps({"plan": plan}).encode("utf-8"), headers=h)
    out = json.loads(body)
    assert status == 200 and out["ok"] is True
    assert len(out["todos"]) == 1 and out["todos"][0]["ok"] is True
    assert any(r.get("subject") == "生物" for r in domain_service._list("review_plans"))


def test_study_platform_entry_passes_token():
    """v251：独立学习平台打开窗口时 URL 必须带 token，否则页面请求会被 401 拦下。"""
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "study_platform.py").read_text(encoding="utf-8")
    assert "/study.html?token=%s" % "" in src or "study.html?token=" in src
    js = (Path(__file__).resolve().parents[1] / "study.js").read_text(encoding="utf-8")
    assert "askToken" in js and "study-token" in js


def test_study_platform_enables_text_select():
    """v257：学习平台窗口必须开启 text_select，否则 pywebview 注入 user-select:none 整页选不了复制不了。"""
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "study_platform.py").read_text(encoding="utf-8")
    assert "text_select=True" in src
    css = (Path(__file__).resolve().parents[1] / "study.css").read_text(encoding="utf-8")
    assert "user-select:text!important" in css
