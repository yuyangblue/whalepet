# -*- coding: utf-8 -*-
"""v213 QQ 插件「可发送 / 群观察 / 空间 cookie 只读放行」离线自检。

不联网、不绑真实端口、不加载主程序：用 FakeCtx 直接驱动 plugins/qq/plugin.py。
覆盖：
  1. 默认只读：不注册 qq_send、不挂 on_reply；get_cookies 不被只读门误拦；
     已读上报永久黑名单仍在；发送动作不在只读白名单。
  2. 关闭只读 + 关自动回复：注册 qq_send、挂 on_reply；群消息全量进信箱但 reply=False。
  3. 关闭只读 + 开自动回复：群消息 reply=True（自动回话开关生效）。
  4. allow 白名单：非名单群/人被 skip，名单内放行。
"""
from __future__ import annotations

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "qq" / "plugin.py"


def load_module():
    spec = importlib.util.spec_from_file_location("qq_plugin_v213", PLUGIN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeCtx:
    def __init__(self, cfg=None):
        self._cfg = dict(cfg or {})
        self.tools = {}
        self.reply_fn = None
        self.pets = []
        self.calls = []

    def get_cfg(self):
        return self._cfg

    def set_cfg(self, patch):
        self._cfg.update(patch or {})

    def register_tool(self, name, desc, schema, fn):
        self.tools[name] = fn

    def on_reply(self, fn):
        self.reply_fn = fn

    def run_http(self, port, handler, host="127.0.0.1"):
        def wrap(path, body, headers=None):
            return handler(path, body, headers or {})
        self.handler = wrap
        return int(port)

    def to_pet(self, payload):
        self.pets.append(payload)

    def http_post(self, url, params, headers=None, timeout=10):
        action = str(url).rstrip("/").rsplit("/", 1)[-1]
        self.calls.append((action, dict(params or {})))
        if action == "get_login_info":
            return {"status": "ok", "retcode": 0,
                    "data": {"user_id": 10001, "nickname": "小号"}}
        if action == "get_cookies":
            return {"status": "ok", "retcode": 0,
                    "data": {"cookies": "skey=ABC; p_skey=XYZ", "bkn": 12345}}
        return {"status": "ok", "retcode": 0, "data": {}}


def group_event(text="大家好", gid=555, uid=777, at_self=False):
    segs = [{"type": "text", "data": {"text": text}}]
    if at_self:
        segs.insert(0, {"type": "at", "data": {"qq": "10001"}})
    return {
        "post_type": "message", "message_type": "group",
        "group_id": gid, "user_id": uid, "self_id": 10001,
        "raw_message": text, "message": segs, "message_id": "g1",
    }


def private_event(text="在吗", uid=999):
    return {
        "post_type": "message", "message_type": "private",
        "user_id": uid, "self_id": 10001,
        "raw_message": text,
        "message": [{"type": "text", "data": {"text": text}}],
        "message_id": "p1",
    }


def main():
    mod = load_module()

    # 1. 默认只读 ---------------------------------------------------------
    ctx = FakeCtx()  # 全默认：readOnly=True, autoReply=False, allow=""
    mod.setup(ctx)

    assert "qq_send" not in ctx.tools, "只读模式不应注册 qq_send"
    assert ctx.reply_fn is None, "只读模式不应挂 on_reply"
    assert "get_cookies" in mod.ALLOWED_ACTIONS, "空间所需 get_cookies 必须在只读白名单"
    assert "mark_msg_as_read" in mod.BLACKLIST_ACTIONS, "已读上报必须永久禁用"
    assert "send_group_msg" not in mod.ALLOWED_ACTIONS, "发送动作不应在只读白名单"

    st = ctx.tools["qq_status"]({})
    assert st.get("ok") and ("空间登录态" in st.get("summary", "") or "cookies" in st.get("summary", "")), st
    assert any(a == "get_cookies" for a, _ in ctx.calls), "qq_status 应实际调用 get_cookies"
    print("[1] 默认只读：无发送工具/回话回调，get_cookies 放行，已读上报仍禁用")

    # 2. 关闭只读、关闭自动回复：可主动发，但群消息不自动回 -------------------
    ctx2 = FakeCtx({"readOnly": False, "hideSend": False, "autoReply": False, "allow": ""})
    mod.setup(ctx2)

    assert "qq_send" in ctx2.tools, "非只读应注册 qq_send"
    assert callable(ctx2.reply_fn), "非只读应挂 on_reply"

    resp = ctx2.handler("/", group_event())
    assert resp.get("ok"), resp
    assert len(ctx2.pets) == 1, "allow 为空时群消息应进信箱"
    p = ctx2.pets[-1]
    assert p["group"] is True and p["message_type"] == "group"
    assert p["reply"] is False, "autoReply 关时不应自动送入 Agent 回话"

    send = ctx2.tools["qq_send"]({"to": "123456", "text": "今晚开会吗"})
    assert send.get("ok"), send
    # v214 起群消息会后台预取群名（get_group_list），故只在发送类调用里断言
    send_calls = [c for c in ctx2.calls if str(c[0]).startswith("send_")]
    assert send_calls and send_calls[-1][0] == "send_private_msg", ctx2.calls
    assert send_calls[-1][1]["user_id"] == "123456"
    print("[2] 可发送模式：qq_send 走 OneBot 私聊发送；群观察全量但不自动回话")

    # 3. 自动回复开关 ------------------------------------------------------
    ctx3 = FakeCtx({"readOnly": False, "autoReply": True, "allow": ""})
    mod.setup(ctx3)
    ctx3.handler("/", group_event(text="有人吗", at_self=True))
    assert ctx3.pets[-1]["reply"] is True, "非只读且 autoReply 开时 reply=True"
    assert ctx3.pets[-1]["mentionMe"] is True
    print("[3] autoReply 开启且被@时标记可自动回话")

    # 只读时即使误配 autoReply 也强制不回
    ctx3b = FakeCtx({"readOnly": True, "autoReply": True, "allow": ""})
    mod.setup(ctx3b)
    ctx3b.handler("/", private_event())
    assert "qq_send" not in ctx3b.tools
    assert ctx3b.pets[-1]["reply"] is False, "只读优先，autoReply 必须被强制关闭"
    print("[3b] 只读优先于 autoReply，不会回话")

    # 4. allow 白名单 ------------------------------------------------------
    ctx4 = FakeCtx({"readOnly": False, "allow": "999, 888"})
    mod.setup(ctx4)
    r_skip = ctx4.handler("/", group_event(gid=555))
    assert r_skip.get("skip") == "not-allowed" and not ctx4.pets, "非白名单群应被过滤"
    r_ok = ctx4.handler("/", private_event(uid=999))
    assert r_ok.get("ok") and len(ctx4.pets) == 1, "白名单私聊应放行"
    print("[4] allow 白名单过滤正确（群号/QQ 号）")

    print("V213_QQ_SEND_CHECK_OK")


if __name__ == "__main__":
    main()
