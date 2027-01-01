# -*- coding: utf-8 -*-
"""v284 邮箱提醒插件测试。

覆盖：邮件解析（中文头 / html 兜底 / 截断）、IMAP 只读增量与基线、
广告判断降级、气泡合并不发系统通知、通用 DPAPI 密钥存储、前端桥接静态断言。
不连真实 IMAP，用 FakeIMAP 模拟服务器返回。
"""
import importlib.util
import os
import tempfile
from pathlib import Path
from integrations import plugins


_HERE = os.path.dirname(os.path.abspath(__file__))
_PLUGIN_PY = os.path.join(_HERE, "..", "plugins", "mail", "plugin.py")

_spec = importlib.util.spec_from_file_location("mail_plugin_v284", _PLUGIN_PY)
mail = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mail)

CRLF = chr(13) + chr(10)


def _raw(subject="测试", frm="张三 <z@whu.edu.cn>", ctype="text/plain", body="你好"):
    return CRLF.join([
        "From: " + frm,
        "Subject: " + subject,
        "Date: Mon, 01 Jan 2024 10:00:00 +0800",
        "Content-Type: " + ctype + "; charset=utf-8",
        "",
        body,
    ]).encode("utf-8")


class FakeCtx:
    def __init__(self, cfg=None, auth="code", chat=None):
        self._cfg = dict(cfg or {})
        self._auth = auth
        self._chat = chat
        self.sent = []
        self.tools = {}
        self.ready = []
        self.logs = []
        self.data_dir = Path(tempfile.mkdtemp())

    def get_cfg(self):
        return dict(self._cfg)

    def secret_get(self, key, default=""):
        return self._auth if key == "authcode" else default

    def secret_has(self, key):
        return bool(self._auth) if key == "authcode" else False

    def chat(self, messages, cfg=None):
        return self._chat(messages) if self._chat else {"ok": False, "err": "no key"}

    def to_pet(self, payload):
        self.sent.append(payload)

    def log(self, msg):
        self.logs.append(msg)

    def register_tool(self, name, desc, params, fn):
        self.tools[name] = fn

    def on_ready(self, fn):
        self.ready.append(fn)


class FakeIMAP:
    def __init__(self, status_line, search_uids, fetch_map):
        self.status_line = status_line
        self.search_uids = list(search_uids)
        self.fetch_map = dict(fetch_map)
        self.selected_readonly = None
        self.fetch_specs = []

    def login(self, user, pwd):
        return ("OK", [b"ok"])

    def status(self, folder, names):
        return ("OK", [self.status_line.encode("utf-8")])

    def select(self, folder, readonly=False):
        self.selected_readonly = readonly
        return ("OK", [b"1"])

    def uid(self, cmd, *args):
        if cmd == "SEARCH":
            data = " ".join(str(x) for x in self.search_uids).encode("utf-8")
            return ("OK", [data])
        if cmd == "FETCH":
            uid = int(args[0])
            self.fetch_specs.append((uid, args[1] if len(args) > 1 else None))
            raw = self.fetch_map.get(uid)
            if raw is None:
                return ("OK", [None])
            return ("OK", [(b"1 (BODY[] {%d}" % len(raw), raw), b")"])
        return ("OK", [b""])

    def logout(self):
        return ("BYE", [b"bye"])


def _patch_connect(monkeypatch, fake):
    monkeypatch.setattr(mail, "_connect", lambda cfg: fake)


# ---------- 解析 ----------
def test_parse_plain_chinese_header():
    info = mail._parse_message(_raw(subject="测试邮件", body="你好，这是一封测试邮件。"))
    assert info["subject"] == "测试邮件"
    assert "张三" in info["from"]
    assert "你好" in info["body"]


def test_parse_encoded_subject():
    info = mail._parse_message(_raw(subject="=?utf-8?b?5rWL6K+V?="))
    assert info["subject"] == "测试"


def test_parse_html_strips_script():
    html = "<html><body><p>Hi <b>there</b></p><script>var x=1</script></body></html>"
    info = mail._parse_message(_raw(ctype="text/html", body=html))
    assert "Hi" in info["body"] and "there" in info["body"]
    assert "var x" not in info["body"]


def test_body_truncated():
    long_body = "A" * (mail._BODY_LIMIT + 500)
    info = mail._parse_message(_raw(body=long_body))
    assert len(info["body"]) <= mail._BODY_LIMIT


# ---------- IMAP 只读增量 / 基线 ----------
def test_first_run_builds_baseline_no_history(monkeypatch):
    fake = FakeIMAP("INBOX (UIDVALIDITY 100 UIDNEXT 50 UNSEEN 3)", [], {})
    _patch_connect(monkeypatch, fake)
    ctx = FakeCtx(cfg={"address": "x@whu.edu.cn"})
    state = {}
    res = mail._check_once(ctx, ctx.get_cfg(), state)
    assert res["ok"] and res["baseline"] and res["new"] == []
    assert state["uidvalidity"] == 100 and state["lastUid"] == 49
    assert state["initialized"] is True
    # 建基线这一轮不应去 SELECT 拉邮件
    assert fake.selected_readonly is None


def test_baseline_when_status_has_no_uidnext(monkeypatch):
    """武大邮箱 STATUS 不回 UIDNEXT：基线要用 UID SEARCH ALL 的最大 UID，且旧状态只重建一次。"""
    fake = FakeIMAP('"INBOX" (UIDVALIDITY 1 UNSEEN 0)', [100, 101, 102], {})
    _patch_connect(monkeypatch, fake)
    ctx = FakeCtx(cfg={"address": "x@whu.edu.cn"})
    # 旧版遗留状态：lastUid 卡在 0
    state = {"uidvalidity": 1, "lastUid": 0, "seenUids": [], "baselineAt": 123}
    res = mail._check_once(ctx, ctx.get_cfg(), state)
    assert res["ok"] and res["baseline"] and res["new"] == []
    assert state["lastUid"] == 102 and state["initialized"] is True

    fake.search_uids = [103]
    fake.fetch_map = {103: _raw(subject="新邮件")}
    res = mail._check_once(ctx, ctx.get_cfg(), state)
    assert res["ok"] and not res["baseline"]
    assert [m["subject"] for m in res["new"]] == ["新邮件"]
    assert state["lastUid"] == 103 and state["seenUids"] == [103]

    fake.search_uids = [102, 103]
    res = mail._check_once(ctx, ctx.get_cfg(), state)
    assert res["ok"] and res["new"] == []


def test_incremental_new_mails(monkeypatch):
    fake = FakeIMAP(
        "INBOX (UIDVALIDITY 100 UIDNEXT 60 UNSEEN 5)",
        [50, 51],
        {50: _raw(subject="一"), 51: _raw(subject="二")},
    )
    _patch_connect(monkeypatch, fake)
    ctx = FakeCtx(cfg={"address": "x@whu.edu.cn"})
    state = {"uidvalidity": 100, "lastUid": 49, "seenUids": [], "initialized": True}
    res = mail._check_once(ctx, ctx.get_cfg(), state)
    assert res["ok"] and not res["baseline"]
    assert [m["uid"] for m in res["new"]] == [50, 51]
    assert {m["subject"] for m in res["new"]} == {"一", "二"}
    assert state["lastUid"] == 51
    assert state["seenUids"] == [50, 51]
    # 只读选择 + BODY.PEEK 拉取
    assert fake.selected_readonly is True
    assert all(spec[1] == "(BODY.PEEK[])" for spec in fake.fetch_specs)


def test_uidvalidity_change_resets_baseline(monkeypatch):
    fake = FakeIMAP("INBOX (UIDVALIDITY 200 UIDNEXT 80 UNSEEN 1)", [79], {79: _raw()})
    _patch_connect(monkeypatch, fake)
    ctx = FakeCtx(cfg={"address": "x@whu.edu.cn"})
    state = {"uidvalidity": 100, "lastUid": 49, "seenUids": [50]}
    res = mail._check_once(ctx, ctx.get_cfg(), state)
    assert res["baseline"] and res["new"] == []
    assert state["uidvalidity"] == 200 and state["lastUid"] == 79


def test_seen_uids_not_repeated(monkeypatch):
    fake = FakeIMAP("INBOX (UIDVALIDITY 100 UIDNEXT 60 UNSEEN 2)", [50, 51],
                    {50: _raw(subject="旧"), 51: _raw(subject="新")})
    _patch_connect(monkeypatch, fake)
    ctx = FakeCtx(cfg={"address": "x@whu.edu.cn"})
    state = {"uidvalidity": 100, "lastUid": 49, "seenUids": [50], "initialized": True}
    res = mail._check_once(ctx, ctx.get_cfg(), state)
    assert [m["uid"] for m in res["new"]] == [51]


def test_missing_auth_returns_error():
    ctx = FakeCtx(cfg={"address": ""}, auth="")
    res = mail._check_once(ctx, ctx.get_cfg(), {})
    assert res["ok"] is False and not res["new"]


# ---------- 判断广告 / 降级 ----------
def test_judge_disabled_uses_base_line():
    ctx = FakeCtx(cfg={"judge": False})
    info = {"from": "a@b.com", "subject": "促销", "body": "买买买"}
    out = mail._judge(ctx, ctx.get_cfg(), info)
    assert "a@b.com" in out and "促销" in out


def test_judge_uses_model_text():
    ctx = FakeCtx(cfg={"judge": True}, chat=lambda m: {"ok": True, "text": "这是广告，别理它"})
    out = mail._judge(ctx, ctx.get_cfg(), {"from": "a@b.com", "subject": "促销", "body": "x"})
    assert out == "这是广告，别理它"


def test_judge_falls_back_without_model():
    ctx = FakeCtx(cfg={"judge": True}, chat=lambda m: {"ok": False, "err": "no key"})
    out = mail._judge(ctx, ctx.get_cfg(), {"from": "a@b.com", "subject": "促销", "body": "x"})
    assert "a@b.com" in out and "促销" in out


# ---------- 气泡提醒（kind=mail，不发系统通知） ----------
def test_notify_single_is_mail_kind():
    ctx = FakeCtx(cfg={"judge": False})
    mail._notify_new(ctx, ctx.get_cfg(), [{"uid": 5, "from": "a@b.com", "subject": "hi"}])
    assert len(ctx.sent) == 1
    p = ctx.sent[0]
    assert p["kind"] == "mail" and p["text"]
    assert 9000 <= p["ms"] <= 24000


def test_notify_multi_merges():
    ctx = FakeCtx(cfg={"judge": False})
    news = [{"uid": 5, "from": "a@b.com", "subject": "一"},
            {"uid": 6, "from": "c@d.com", "subject": "二"}]
    mail._notify_new(ctx, ctx.get_cfg(), news)
    assert len(ctx.sent) == 1
    assert "2 封新邮件" in ctx.sent[0]["text"]


# ---------- 通用 DPAPI 密钥存储（无 DPAPI 时 b64 兜底，且不落明文） ----------
def test_plugin_secret_store_roundtrip():
    d = tempfile.mkdtemp()
    host = plugins.PluginHost([d], os.path.join(d, "plugins.json"))
    host.secret_set("mail", "authcode", "TOPSECRET")
    assert host.secret_get("mail", "authcode") == "TOPSECRET"
    assert host.secret_has("mail", "authcode")
    blob = Path(d, "plugins_secret.bin").read_bytes()
    assert b"TOPSECRET" not in blob
    host.secret_set("mail", "authcode", "")
    assert not host.secret_has("mail", "authcode")


# ---------- 端到端接线：模型判断回调 & 桌宠窗口收提醒 ----------
def test_sidecar_wires_plugin_chat_and_pet_polls_events():
    root = os.path.join(_HERE, "..")
    sidecar = open(os.path.join(root, "study_sidecar.py"), encoding="utf-8").read()
    runtime = open(os.path.join(root, "integrations", "plugins_runtime.py"), encoding="utf-8").read()
    pet = open(os.path.join(root, "tauri", "src", "PetWindow.vue"), encoding="utf-8").read()
    app = open(os.path.join(root, "tauri", "src", "App.vue"), encoding="utf-8").read()

    # sidecar 给插件宿主接上模型：邮件才能被 AI 判断是否广告
    assert "_plugin_chat" in sidecar and "chat=_plugin_chat" in sidecar
    assert "chat=None" in runtime and "chat=chat" in runtime
    # 桌宠窗口常驻轮询事件，没有主面板也能气泡提醒，同时广播给主面板做 toast
    assert "fetchEvents" in pet and "pollAgentEvents" in pet and "showSay" in pet and "agent-event" in pet
    assert "fetchEvents" not in app and "agent-event" in app and "showToast" in app
