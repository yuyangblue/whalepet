# -*- coding: utf-8 -*-
"""Tauri 教务自动登录抓取：脚本、状态、清洗与落库。"""
import json
from integrations import jwgl_hub



class _FakeStudyHub:
    def __init__(self):
        self.applied = []
        self.courses = []

    class _Dsvc:
        def __init__(self, outer):
            self.outer = outer

        def _list(self, kind):
            return self.outer.courses if kind == "courses" else []

        def apply(self, op):
            self.outer.applied.append(op)
            if op["kind"] == "course_add":
                self.outer.courses.append({"id": "c%d" % len(self.outer.courses),
                                           "name": op.get("name")})
            return {"ok": True, "id": "x"}

    @property
    def dsvc(self):
        return self._Dsvc(self)


def _call(hub, method, path, payload=None):
    body = json.dumps(payload).encode("utf-8") if payload is not None else b""
    return hub.handle(method, path, body, {"X-Study-Token": "tok"}, {})


def test_jwgl_scripts_and_status():
    fake = _FakeStudyHub()
    hub = jwgl_hub.JwglHub(fake)
    code, _ct, body = _call(hub, "GET", "/api/study/jwgl/scripts")
    data = json.loads(body.decode("utf-8"))
    assert code == 200 and data["ok"]
    assert "jwgl.whu.edu.cn" in data["home"]
    assert "xskbcx_cxXskbcxIndex" in data["kbUrls"][0]
    assert "kbgrid_table" in data["scrapeJs"] and "btn_cx" in data["queryJs"]

    code, _ct, body = _call(hub, "POST", "/api/study/jwgl/status",
                            {"state": "waiting", "msg": "请登录", "items": 3})
    assert code == 200 and json.loads(body.decode("utf-8"))["state"] == "waiting"
    code, _ct, body = _call(hub, "GET", "/api/study/jwgl/status")
    st = json.loads(body.decode("utf-8"))
    assert st["ok"] and st["items"] == 3 and st["msg"] == "请登录" and st["atMs"] > 0


def test_jwgl_import_normalizes_and_replaces_courses():
    fake = _FakeStudyHub()
    fake.courses.append({"id": "old", "name": "旧课"})
    hub = jwgl_hub.JwglHub(fake)
    payload = {
        "reason": "ok",
        "term": {"year": "2026-2027", "half": "1", "label": "2026-2027 学年 第 1 学期"},
        "items": [
            {"name": "高等数学", "day": 1, "periodText": "1-2",
             "weekText": "1-16周", "place": "教三 201"},
        ],
    }
    code, _ct, body = _call(hub, "POST", "/api/study/jwgl/import",
                            {"payload": json.dumps(payload), "replace": True})
    res = json.loads(body.decode("utf-8"))
    assert code == 200 and res["ok"] and res["imported"] >= 1
    kinds = [x["kind"] for x in fake.applied]
    assert "course_delete" in kinds and "course_add" in kinds
    st = json.loads(_call(hub, "GET", "/api/study/jwgl/status")[2].decode("utf-8"))
    assert st["state"] == "ready" and st["items"] >= 1


def test_jwgl_import_rejects_off_page_and_stale_term():
    hub = jwgl_hub.JwglHub(_FakeStudyHub())
    for reason in ("off-page", "stale-term", "table-not-found"):
        code, _ct, body = _call(hub, "POST", "/api/study/jwgl/import",
                                {"payload": {"reason": reason, "items": []}})
        res = json.loads(body.decode("utf-8"))
        assert code == 200 and not res["ok"]
    assert _call(hub, "GET", "/api/study/jwgl/unknown")[0] == 404
