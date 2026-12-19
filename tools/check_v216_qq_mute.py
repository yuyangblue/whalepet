# -*- coding: utf-8 -*-
"""v216 群免打扰规则离线自检。

用假插件宿主直接跑 plugins/qq/plugin.py 的 setup：
- 命中免打扰的群普通消息不 to_pet；
- @我 一定穿透，@全体 默认不穿透、可开关；
- 指定群名单 / 全局开关 / 私聊不受影响；
- qq_status 能说明静默规则与主动翻历史的入口。
不联网、不启动桌宠。
"""
from __future__ import annotations

import importlib.util
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "qq" / "plugin.py"
MANIFEST = ROOT / "plugins" / "qq" / "plugin.json"

spec = importlib.util.spec_from_file_location("qq_plugin_mute", PLUGIN)
qq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qq)

SELF = "3447546178"


def test_reason_matrix():
    f = qq._mute_reason
    assert f({}, "1", False, False) == ""
    assert f({"muteAllGroups": True}, "1", False, False) == "all"
    # @我永远穿透，哪怕在全局免打扰 + 名单里
    assert f({"muteAllGroups": True, "muteGroups": "1"}, "1", True, False) == ""
    # @全体默认不穿透全局免打扰
    assert f({"muteAllGroups": True}, "1", False, True) == "all"
    # 打开 @全体穿透开关
    assert f({"muteAllGroups": True, "muteAtAllBypass": True}, "1", False, True) == ""
    # 名单命中 / 未命中
    assert f({"muteGroups": "114, 222"}, "114", False, False) == "list"
    assert f({"muteGroups": "114，222"}, "333", False, False) == ""
    # 非免打扰群的 @全体 本来就放行（reason 为空），与开关无关
    assert f({}, "9", False, True) == ""
    print("[1] 免打扰判定矩阵正确")


class FakeCtx:
    def __init__(self, cfg):
        self.cfg = dict(cfg)
        self.pets = []
        self.tools = {}
        self.handler = None

    def get_cfg(self):
        return self.cfg

    def set_cfg(self, patch):
        self.cfg.update(patch)

    def run_http(self, port, handler):
        self.handler = handler
        return port

    def on_reply(self, fn):
        pass

    def register_tool(self, name, *_a):
        # 签名 register_tool(name, desc, schema, fn)，fn 永远是最后一个参数
        self.tools[name] = _a[-1]

    def to_pet(self, payload):
        self.pets.append(payload)

    def http_post(self, url, params=None, headers=None, timeout=10):
        if url.endswith("get_login_info"):
            return {"status": "ok", "retcode": 0,
                    "data": {"nickname": "yy", "user_id": int(SELF)}}
        if url.endswith("get_cookies"):
            return {"status": "ok", "retcode": 0,
                    "data": {"cookies": "skey=x; p_skey=y", "bkn": "1262634842"}}
        if url.endswith("get_group_list"):
            return {"status": "ok", "retcode": 0, "data": []}
        return {"status": "failed", "retcode": 1404, "message": "unexpected"}


def group_event(text="大家好", gid=1140632304, uid=2730121679, at_me=False, at_all=False,
                message_type="group"):
    segs = []
    if at_me:
        segs.append({"type": "at", "data": {"qq": SELF}})
    if at_all:
        segs.append({"type": "at", "data": {"qq": "all"}})
    segs.append({"type": "text", "data": {"text": text}})
    return {
        "post_type": "message", "message_type": message_type,
        "group_id": gid, "user_id": uid, "self_id": int(SELF),
        "message": segs, "raw_message": text,
        "sender": {"nickname": "Jowls", "card": "Jowls"},
    }


def fresh(cfg=None):
    ctx = FakeCtx(cfg or {})
    qq.setup(ctx)
    return ctx


def dispatch(ctx, event):
    # 宿主 HTTP 回调签名是 handler(path, body, headers)
    return ctx.handler("/onebot", event, {})


def test_handler_routing():
    # 默认配置：普通群消息照常推送
    ctx = fresh()
    r = dispatch(ctx, group_event())
    assert r.get("ok") and len(ctx.pets) == 1, r

    # 全局免打扰：普通群消息被静默，不进 to_pet
    ctx = fresh({"muteAllGroups": True})
    r = dispatch(ctx, group_event(text="闲聊"))
    assert r.get("skip") == "group-muted" and r.get("reason") == "all", r
    assert ctx.pets == []

    # @我穿透，且带 atMe/mentionMe
    r = dispatch(ctx, group_event(text="在吗", at_me=True))
    assert len(ctx.pets) == 1
    p = ctx.pets[0]
    assert p["mentionMe"] is True and p["atMe"] is True and p["group"] is True

    # @全体默认被全局免打扰拦下
    before = len(ctx.pets)
    r = dispatch(ctx, group_event(text="通知", at_all=True))
    assert r.get("skip") == "group-muted" and ctx.pets == ctx.pets[:before]

    # 打开 @全体穿透后放行
    ctx.cfg["muteAtAllBypass"] = True
    r = dispatch(ctx, group_event(text="通知2", at_all=True))
    assert r.get("ok") and len(ctx.pets) == before + 1
    assert ctx.pets[-1]["mentionMe"] is True and ctx.pets[-1].get("atMe") is False

    # 名单模式：命中群静默，其他群正常
    ctx = fresh({"muteGroups": "1140632304, 842113769"})
    assert dispatch(ctx, group_event(gid=1140632304)).get("skip") == "group-muted"
    assert dispatch(ctx, group_event(gid=999)).get("ok")
    # 名单群里 @我仍穿透
    assert dispatch(ctx, group_event(gid=1140632304, at_me=True)).get("ok")

    # 私聊不受群免打扰影响
    ctx = fresh({"muteAllGroups": True})
    r = dispatch(ctx, group_event(message_type="private", gid=0))
    assert r.get("ok") and len(ctx.pets) == 1 and ctx.pets[0]["group"] is False
    print("[2] 消息入口静默/穿透/私聊边界正确")


def test_status_and_manifest():
    ctx = fresh({"muteAllGroups": True})
    dispatch(ctx, group_event(text="一条普通消息"))
    fn = ctx.tools.get("qq_status")
    assert fn, "qq_status 工具应已注册"
    out = fn({})
    assert out.get("ok") and "免打扰" in out["summary"], out
    assert "qq_history" in out["summary"], "应提示可主动翻历史"
    assert "静默 1 条" in out["summary"], out["summary"]

    mf = json.loads(MANIFEST.read_text("utf-8"))
    assert tuple(int(x) for x in mf["version"].split(".")[:2]) >= (1, 7)
    keys = {c["key"] for c in mf["config"]}
    assert {"muteAllGroups", "muteGroups", "muteAtAllBypass"} <= keys
    print("[3] 状态文案与 manifest 配置项正确")


if __name__ == "__main__":
    test_reason_matrix()
    test_handler_routing()
    test_status_and_manifest()
    print("V216_QQ_MUTE_CHECK_OK")
