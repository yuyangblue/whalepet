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


def test_geometry_fits_small_high_dpi_workarea(monkeypatch):
    # 1560x1040 @ 200% => 逻辑工作区 780x520；不能再返回 1180x840
    monkeypatch.setattr(j, "_workarea_for_point", lambda cx, cy: (0, 0, 780, 520))
    geo = j._diagonal_geometry((726, 76, 1406, 570))
    assert geo is not None
    x, y, w, h = geo
    assert w <= 780 - 16 and h <= 520 - 16
    assert 0 <= x <= 780 - w and 0 <= y <= 520 - h


def test_geometry_falls_back_to_centered_even_without_pet_rect(monkeypatch):
    monkeypatch.setattr(j, "_workarea_for_point", lambda cx, cy: (0, 0, 780, 520))
    geo = j._diagonal_geometry(None)
    assert geo is not None
    x, y, w, h = geo
    assert w <= 780 - 16 and h <= 520 - 16
    assert x >= 0 and y >= 0 and x + w <= 780 and y + h <= 520
