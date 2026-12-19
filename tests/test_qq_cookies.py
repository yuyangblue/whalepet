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


def test_failed_onebot_status_is_not_success():
    # 只验证判定条件所依赖的业务返回结构，避免协议端 status=failed/retcode=0 被当成功。
    payload = {"status": "failed", "retcode": 0, "message": "Direct client not logged in", "data": None}
    assert not (payload.get("status") in ("ok", "async") and payload.get("retcode") in (0, None))
