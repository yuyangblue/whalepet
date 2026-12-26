# -*- coding: utf-8 -*-
import importlib
import sys
from pathlib import Path

import pytest

PET = Path(__file__).resolve().parents[1]
PLUGIN_SRC = PET / "plugins"


def _load_providers():
    p = str(PLUGIN_SRC / "checkin")
    if p not in sys.path:
        sys.path.insert(0, p)
    return importlib.import_module("ai_checkin.providers")


def test_codearts_signature_matches_official_reference():
    """SDK-HMAC-SHA256 签名必须与开源实现 dsh-checkin-all 的 codearts.js 逐字节一致。"""
    pv = _load_providers()
    date = "20240102T030405Z"
    cases = [
        ("GET",
         "https://snap-access.cn-north-4.myhuaweicloud.com/snap-manager/v1/statistics/plugin", None,
         "SDK-HMAC-SHA256 Access=AKIDTEST,SignedHeaders=host;x-sdk-content-sha256;x-sdk-date;"
         "x-security-token,Signature=6a57f9ee7b9075c70defb69b417646914b3428ef0ec3567a0c3949831e2d6dba"),
        ("GET",
         "https://snap-access.cn-north-4.myhuaweicloud.com/v1/ops/delivery?channel=IDE", None,
         "SDK-HMAC-SHA256 Access=AKIDTEST,SignedHeaders=host;x-sdk-content-sha256;x-sdk-date;"
         "x-security-token,Signature=b55ed8cc4a1f7e6d3dfa5fcf5a516bb1ab2e2d63a389240917cccd3d80900fb6"),
        ("POST",
         "https://snap-access.cn-north-4.myhuaweicloud.com/v1/ops/claim",
         '{"campaignId":"c1","channel":"IDE"}',
         "SDK-HMAC-SHA256 Access=AKIDTEST,SignedHeaders=content-type;host;x-sdk-content-sha256;"
         "x-sdk-date;x-security-token,"
         "Signature=599f2abcc0e3b7b4781a55e0730b3992d2b40bec0a3afab9502285a3e206cd59"),
    ]
    for method, url, body, want in cases:
        h = pv._codearts_authorization("AKIDTEST", "SKsecret123", "STtokenXYZ", method, url, body, date=date)
        assert h["Authorization"] == want
        assert h["Agent-Type"] == "PromptCenter" and h["X-Language"] == "zh-cn"

    # 无 security_token（永久 AK/SK）时不带该头
    h = pv._codearts_authorization(
        "AKID2", "SKother456", "", "GET",
        "https://snap-access.cn-north-4.myhuaweicloud.com/snap-manager/v1/statistics/plugin", None, date=date)
    assert h["Authorization"] == (
        "SDK-HMAC-SHA256 Access=AKID2,SignedHeaders=host;x-sdk-content-sha256;x-sdk-date,"
        "Signature=282e220e36345aee8dd3834bd7fd03e8a1e823e4f60ee3d26880e817b0791363")
    assert "x-security-token" not in {k.lower() for k in h}


def test_all_providers_includes_codearts():
    pv = _load_providers()
    keys = [p.key for p in pv.all_providers()]
    assert "codearts" in keys
    assert keys[-1] == "doubao"  # 豆包仍在（关闭窗口逻辑依赖它）


def test_codearts_credential_from_file_and_env(tmp_path, monkeypatch):
    pv = _load_providers()
    for k in ("CODEARTS_AK", "CODEARTS_SK", "CODEARTS_ST"):
        monkeypatch.delenv(k, raising=False)

    f = tmp_path / "codearts.json"
    f.write_text('{"access_key_id":"AKFILE","secret_access_key":"SKFILE"}', encoding="utf-8")
    p = pv.CodeArtsProvider()
    p.CRED_FILE = str(f)
    cred = p._load_credential()
    assert cred == {"access_key_id": "AKFILE", "secret_access_key": "SKFILE", "security_token": ""}

    # 环境变量优先
    monkeypatch.setenv("CODEARTS_AK", "AKENV")
    monkeypatch.setenv("CODEARTS_SK", "SKENV")
    monkeypatch.setenv("CODEARTS_ST", "STENV")
    cred2 = p._load_credential()
    assert cred2["access_key_id"] == "AKENV" and cred2["security_token"] == "STENV"

    # 没文件也没环境变量 -> NotLoggedIn
    p2 = pv.CodeArtsProvider()
    p2.CRED_FILE = str(tmp_path / "missing.json")
    monkeypatch.delenv("CODEARTS_AK", raising=False)
    monkeypatch.delenv("CODEARTS_SK", raising=False)
    with pytest.raises(pv.NotLoggedIn):
        p2._load_credential()


def _install_fake_backend(pv, monkeypatch, state):
    def fake_request(cred, method, path, payload=None, timeout=20):
        if path.startswith("/snap-manager/v1/statistics/plugin"):
            return 200, {
                "package": {"is_credit_package": True, "package_name_cn": "CodeArts 专业版"},
                "metrics": [{"name": "usageTotalPackageCredit", "package_credit_remain": 123.5}],
            }, "{}"
        if path.startswith("/v1/ops/delivery"):
            item = {"type": "USER_LOGIN", "campaignId": "camp1",
                    "claimable": state["claimable"], "status": state["status"], "benefitAmount": 50}
            return 200, {"code": 0, "data": {"items": [item]}}, "{}"
        if path == "/v1/ops/claim":
            assert payload == {"campaignId": "camp1", "channel": "IDE"}
            state["claims"] += 1
            state["claimable"] = False
            state["status"] = "CLAIMED"
            return 200, {"code": 0, "data": {"id": "b1", "credit": 50}}, "{}"
        if path == "/v1/ops/confirm":
            assert payload == {"campaignId": "camp1"}
            state["confirmed"] += 1
            return 200, {"code": 0, "data": {}}, "{}"
        return 404, None, "unknown"

    monkeypatch.setattr(pv, "_codearts_request", fake_request)


def test_codearts_refresh_ready_then_claim_success(monkeypatch):
    pv = _load_providers()
    state = {"claimable": True, "status": "CLAIMABLE", "claims": 0, "confirmed": 0}
    _install_fake_backend(pv, monkeypatch, state)
    p = pv.CodeArtsProvider()
    monkeypatch.setattr(p, "_load_credential",
                        lambda: {"access_key_id": "AK", "secret_access_key": "SK", "security_token": ""})

    st = p.refresh()
    assert st.status == pv.READY and st.status_text == "待签到"
    assert st.balance == 123.5
    assert "50" in st.note

    st2, msg = p.claim()
    assert st2.status == pv.DONE
    assert "签到成功" in msg and "50" in msg
    assert state["claims"] == 1 and state["confirmed"] == 1


def test_codearts_refresh_done_none_and_nologin(monkeypatch):
    pv = _load_providers()

    # 已领取 -> DONE
    state = {"claimable": False, "status": "CLAIMED", "claims": 0, "confirmed": 0}
    _install_fake_backend(pv, monkeypatch, state)
    p = pv.CodeArtsProvider()
    monkeypatch.setattr(p, "_load_credential",
                        lambda: {"access_key_id": "AK", "secret_access_key": "SK", "security_token": ""})
    st = p.refresh()
    assert st.status == pv.DONE

    # 非积分计费账户 -> NONE
    monkeypatch.setattr(pv, "_codearts_request", lambda *a, **k: (
        200, {"package": {"is_token_package": True}, "metrics": []}, "{}"))
    st = p.refresh()
    assert st.status == pv.NONE and "Token" in st.note

    # 没有凭据 -> NOLOGIN
    def _raise():
        raise pv.NotLoggedIn("no cred")
    monkeypatch.setattr(p, "_load_credential", _raise)
    st = p.refresh()
    assert st.status == pv.NOLOGIN


def test_codearts_request_sends_signed_http(monkeypatch):
    """端到端：_codearts_request 真正发出带签名的 HTTP 请求，body 与解析正确。"""
    import json as _json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    pv = _load_providers()
    captured = {}

    class Handler(BaseHTTPRequestHandler):
        def _handle(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            captured.update({
                "method": self.command,
                "path": self.path,
                "authorization": self.headers.get("Authorization"),
                "agent_type": self.headers.get("Agent-Type"),
                "body": body.decode("utf-8") if body else "",
            })
            payload = _json.dumps({"code": 0, "data": {"items": []}}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        do_GET = _handle
        do_POST = _handle

        def log_message(self, *args):
            pass

    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.handle_request, daemon=True)
    thread.start()
    try:
        monkeypatch.setattr(pv, "CODEARTS_BASE", "http://127.0.0.1:%d" % port)
        cred = {"access_key_id": "AK", "secret_access_key": "SK", "security_token": "ST"}
        status, obj, raw = pv._codearts_request(
            cred, "POST", "/v1/ops/claim", {"campaignId": "c1", "channel": "IDE"}, timeout=10)
    finally:
        thread.join(5)
        srv.server_close()

    assert status == 200
    assert obj == {"code": 0, "data": {"items": []}}
    assert captured["method"] == "POST" and captured["path"] == "/v1/ops/claim"
    assert captured["agent_type"] == "PromptCenter"
    assert "SignedHeaders=content-type;host;x-sdk-content-sha256;x-sdk-date;x-security-token" in captured["authorization"]
    assert captured["body"] == '{"campaignId":"c1","channel":"IDE"}'
