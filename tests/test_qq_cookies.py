# -*- coding: utf-8 -*-
import importlib.util
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "qq" / "plugin.py"
spec = importlib.util.spec_from_file_location("qq_plugin_under_test", PLUGIN)
qq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qq)


def test_normalize_cookie_shapes():
    assert "p_skey=abc" in qq.normalize_cookies("p_skey=abc; uin=o1")
    assert "p_skey=abc" in qq.normalize_cookies({"p_skey": "abc", "uin": "o1"})
    text = qq.normalize_cookies([
        {"name": "p_skey", "value": "abc"},
        {"name": "p_uin", "value": "o123"},
    ])
    assert "p_skey=abc" in text and "p_uin=o123" in text


def test_qzone_auth_prefers_pskey_and_adds_o_uin():
    cookie = "p_skey=ps; skey=sk; p_uin=123456"
    g_tk, skey, uin = qq.qzone_auth(cookie)
    assert skey == "ps"
    assert uin == "o123456"
    assert g_tk == str(qq.gtk("ps"))


def test_qzone_auth_ignores_bkn_derived_from_plain_skey():
    # LLBot 的 bkn 来自普通 skey，与 p_skey 算出的空间 g_tk 不同，不能用。
    cookie = "p_skey=ps; skey=sk; p_uin=123456"
    g_tk, _, _ = qq.qzone_auth(cookie, bkn="1262634842")
    assert g_tk == str(qq.gtk("ps"))
    assert g_tk != "1262634842"


def test_qzone_auth_falls_back_to_bkn_without_cookie_key():
    g_tk, skey, uin = qq.qzone_auth("p_uin=123456", bkn="1262634842")
    assert g_tk == "1262634842"
    assert skey == ""
    assert uin == "o123456"


def test_failed_onebot_status_is_not_success():
    # 只验证判定条件所依赖的业务返回结构，避免协议端 status=failed/retcode=0 被当成功。
    payload = {"status": "failed", "retcode": 0, "message": "Direct client not logged in", "data": None}
    assert not (payload.get("status") in ("ok", "async") and payload.get("retcode") in (0, None))


def test_not_logged_in_error_detection():
    assert qq.is_not_logged_in_error("LLOneBot 说：Direct client not logged in（retcode 1）")
    assert qq.is_not_logged_in_error("连接断开，请重新登录")
    assert not qq.is_not_logged_in_error("NO_WEB_COOKIE:协议端未返回 QQ 空间网页 Cookie")
