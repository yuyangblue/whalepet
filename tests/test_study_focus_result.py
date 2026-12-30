# -*- coding: utf-8 -*-
"""v264：专注成果（文字 + 图片，可选）、待办直接专注与图片上传/读取。"""
import base64
import json
import time
from datetime import date

from domain.domain_service import DomainService

from domain.domain_store import DomainStore
from domain import study_hub
PNG_1X1 = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAF"
           "gQIAH8Q2WQAAAABJRU5ErkJggg==")


def _svc(tmp_path):
    store = DomainStore(tmp_path / "domain.db", data_path=tmp_path / "data.json")
    return DomainService(store, data_provider=lambda: {})


def test_focus_result_text_and_images_live_end_plan_and_clear(tmp_path):
    svc = _svc(tmp_path)
    pid = svc.apply({"kind": "review_add", "op_id": "fr-plan", "subject": "高数",
                     "chapter": "积分", "date": date.today().isoformat(),
                     "note": "复习笔记"})["data"]["id"]
    r = svc.apply({"kind": "focus_start", "op_id": "fr-start", "plan_id": pid, "countup": True})
    assert r["ok"], r
    live = svc.snapshot()["focus"]
    at = live["at"]
    assert live["result"] == {"text": "", "images": [], "updatedAt": ""}

    img = {"file": "focus/" + "a" * 24 + ".jpg", "name": "草稿.jpg", "mime": "image/jpeg"}
    bad = {"file": "../evil.jpg", "name": "坏文件", "mime": "image/jpeg"}
    r = svc.apply({"kind": "focus_result_save", "op_id": "fr-save", "at": at,
                   "text": "复习了定积分\n做了 10 道题", "images": [img, bad]})
    assert r["ok"] and r["result"]["text"] == "复习了定积分\n做了 10 道题", r
    assert r["result"]["images"] == [img], r
    live = svc.snapshot()["focus"]
    assert live["result"]["text"] == "复习了定积分\n做了 10 道题"
    assert live["result"]["images"] == [img]
    # 不存在的轮次不能写
    rr = svc.apply({"kind": "focus_result_save", "op_id": "fr-miss", "at": 123,
                    "text": "x", "images": []})
    assert rr["ok"] is False and rr.get("code") == "E_NOTFOUND"

    # 结束专注：成果跟着进入专注记录、计划记录和今日轮次列表
    r = svc.apply({"kind": "focus_end", "op_id": "fr-end", "at": at})
    assert r["ok"], r
    rec = next(x for x in svc._list("focus") if int(x.get("at") or 0) == at)
    assert rec["result"]["text"] == "复习了定积分\n做了 10 道题"
    assert rec["result"]["images"] == [img]
    plan = next(x for x in svc._list("review_plans") if x.get("id") == pid)
    f_rec = next(e for e in plan["records"] if e.get("type") == "focus")
    assert f_rec["result"]["images"] == [img]
    svc.apply({"kind": "focus_decide", "op_id": "fr-later", "action": "later", "at": at})
    snap = svc.snapshot()
    assert snap["focus"] is None
    round0 = next(x for x in snap["focusRounds"] if int(x["at"]) == at)
    assert round0["result"]["text"].startswith("复习了定积分")

    # 结束后改成果：同步专注记录、计划记录与快照
    r = svc.apply({"kind": "focus_result_save", "op_id": "fr-edit", "at": at,
                   "text": "改：错题整理完了", "images": []})
    assert r["ok"] and r["result"]["images"] == [], r
    rec = next(x for x in svc._list("focus") if int(x.get("at") or 0) == at)
    assert rec["result"] == {"text": "改：错题整理完了", "images": [],
                             "updatedAt": rec["result"]["updatedAt"]}
    plan = next(x for x in svc._list("review_plans") if x.get("id") == pid)
    f_rec = next(e for e in plan["records"] if e.get("type") == "focus")
    assert f_rec["result"]["text"] == "改：错题整理完了"
    round0 = next(x for x in svc.snapshot()["focusRounds"] if int(x["at"]) == at)
    assert round0["result"]["text"] == "改：错题整理完了"

    # 都留空 = 清空成果（不删专注记录）
    r = svc.apply({"kind": "focus_result_save", "op_id": "fr-clear", "at": at,
                   "text": "  ", "images": []})
    assert r["ok"] and r["result"] == {"text": "", "images": [], "updatedAt": ""}, r
    rec = next(x for x in svc._list("focus") if int(x.get("at") or 0) == at)
    assert "result" not in rec
    plan = next(x for x in svc._list("review_plans") if x.get("id") == pid)
    f_rec = next(e for e in plan["records"] if e.get("type") == "focus")
    assert "result" not in f_rec
    round0 = next(x for x in svc.snapshot()["focusRounds"] if int(x["at"]) == at)
    assert round0["result"]["text"] == "" and round0["result"]["images"] == []


def test_todo_focus_can_record_result_or_leave_blank(tmp_path):
    svc = _svc(tmp_path)
    tid = svc.apply({"kind": "todo_add", "op_id": "ft-add", "text": "概率论",
                     "at": "2027-01-11T00:24"})["id"]
    r = svc.apply({"kind": "focus_start", "op_id": "ft-start", "id": tid, "countup": True})
    assert r["ok"], r
    snap = svc.snapshot()
    assert snap["focus"]["id"] == tid and snap["focus"]["todo"] == "概率论"
    at = snap["focus"]["at"]
    time.sleep(0.05)
    # 只写文字也可以，不传 images 也行
    r = svc.apply({"kind": "focus_result_save", "op_id": "ft-save", "text": "背了特征函数"})
    assert r["ok"] and r["at"] == at and r["result"]["images"] == [], r
    assert svc._live_round()["status"] == "running"
    # 默认 at 也能定位当前活跃轮次
    r = svc.apply({"kind": "focus_result_save", "op_id": "ft-save2", "text": "背了特征函数和极限定理"})
    assert r["ok"] and r["at"] == at, r
    r = svc.apply({"kind": "focus_end", "op_id": "ft-end", "at": at})
    assert r["ok"], r
    rec = next(x for x in svc._list("focus") if int(x.get("at") or 0) == at)
    assert rec["result"]["text"] == "背了特征函数和极限定理"
    assert rec["todoId"] == tid
    # 待办本身保持未完成（是否完成仍由用户决定）
    assert next(x for x in svc._todos() if x.get("id") == tid)["done"] is False

    # 另一轮不写成果直接结束：允许留空，轮次无 result 字段
    r = svc.apply({"kind": "focus_start", "op_id": "ft2-start", "id": tid, "countup": True})
    assert r["ok"], r
    at2 = svc.snapshot()["focus"]["at"]
    r = svc.apply({"kind": "focus_end", "op_id": "ft2-end", "at": at2})
    assert r["ok"], r
    rec2 = next(x for x in svc._list("focus") if int(x.get("at") or 0) == at2)
    assert "result" not in rec2


def test_upload_image_media_route_and_mcp(tmp_path):
    svc = _svc(tmp_path)
    hub = study_hub.StudyHub(svc, tmp_path)
    raw = base64.b64decode(PNG_1X1)
    payload = {"name": "../成果 1.png", "data": "data:image/png;base64," + PNG_1X1}
    up = hub.upload_focus_image(payload)
    assert up["ok"], up
    image = up["image"]
    assert image["file"].startswith("focus/") and image["file"].endswith(".png")
    assert image["name"] == "成果 1.png" and image["mime"] == "image/png"
    assert image["size"] == len(raw)
    assert (tmp_path / "study_uploads" / image["file"]).read_bytes() == raw

    # POST /api/study/upload_image + GET /api/study/media/<file>，未授权拒绝
    status, ctype, body = hub.handle(
        "POST", "/api/study/upload_image",
        body=json.dumps(payload).encode("utf-8"),
        headers={"X-Study-Token": hub.token})
    assert status == 200 and json.loads(body)["ok"] is True
    status, ctype, body = hub.handle(
        "GET", "/api/study/media/" + image["file"],
        headers={"X-Study-Token": hub.token})
    assert status == 200 and ctype == "image/png" and body == raw
    status, ctype, body = hub.handle(
        "GET", "/api/study/media/" + image["file"],
        query={"token": hub.token})
    assert status == 200 and body == raw
    status, _, _ = hub.handle("GET", "/api/study/media/" + image["file"])
    assert status == 401
    status, _, _ = hub.handle("GET", "/api/study/media/../domain.db",
                              headers={"X-Study-Token": hub.token})
    assert status == 404
    assert hub.upload_focus_image({"data": "data:text/plain;base64,aGVsbG8="})["ok"] is False
    assert hub.upload_focus_image({"data": "data:image/png;base64,aGVsbG8="})["ok"] is False
    assert hub.upload_focus_image({"data": "data:image/png;base64,"})["ok"] is False

    # MCP：记录专注成果（传图片引用）
    tid = svc.apply({"kind": "todo_add", "op_id": "fm-add", "text": "计导"})["id"]
    assert svc.apply({"kind": "focus_start", "op_id": "fm-start", "id": tid,
                      "countup": True})["ok"]
    res = hub.mcp_call("study_focus_result_save",
                       {"text": "计导笔记拍照", "images": [image]})
    assert res["ok"] and res["result"]["text"] == "计导笔记拍照", res
    assert res["result"]["images"][0]["file"] == image["file"]
    tools = {t["name"]: t for t in study_hub.MCP_TOOLS}
    assert "study_focus_result_save" in tools
    assert "images" in tools["study_focus_result_save"]["inputSchema"]["properties"]
