# -*- coding: utf-8 -*-
"""v238：教务导入状态心跳与关窗兜底（纯逻辑，不开窗口）。"""
import time

import jwgl_import as j


def test_state_has_numeric_heartbeat():
    j._jwgl_set("login", "在窗口里登录一次")
    st = j.status()
    assert isinstance(st.get("atMs"), (int, float)) and st["atMs"] > 0
    assert isinstance(st.get("at"), str) and len(st["at"]) == 8
    assert st["state"] == "login"


def test_heartbeat_refreshes_without_state_change():
    j._jwgl_set("login", "在窗口里登录一次")
    before = j.status()["atMs"]
    time.sleep(0.01)
    j._jwgl_set(msg="在窗口里登录一次")
    after = j.status()["atMs"]
    assert after > before
    assert j.status()["state"] == "login"
