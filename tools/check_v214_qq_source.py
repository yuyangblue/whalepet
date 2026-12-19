# -*- coding: utf-8 -*-
"""v214 QQ 来信来源标注 / 非文字占位 / 信箱免确认 离线自检。

不联网、不绑真实端口：用 FakeCtx 驱动 plugins/qq/plugin.py，并对路由与前端源码做断言。

覆盖：
  1. 群消息 sourceLabel 含群名、群号、群名片；私聊含昵称与 QQ 号；time 透传。
  2. 纯图片 + @ 的消息不再因文本为空被丢弃，生成 [图片]/@我 占位且 mentionMe=True。
  3. inbox_ack 不再需要 UI 确认；px_qq_send 仍在发送确认名单（发送确认不回退）。
  4. Agent 工具声明里移除 inbox_ack；前端值守改为自动收尾、不再要求模型逐条 ack；
     index.html 缓存号已递增。
"""
from __future__ import annotations

import importlib.util
import pathlib
import re
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "qq" / "plugin.py"
ROUTER = ROOT / "agent_tool_router.py"
MAIN = ROOT / "main.py"
APPJS = ROOT / "app.js"
INDEX = ROOT / "index.html"
MANIFEST = ROOT / "plugins" / "qq" / "plugin.json"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeCtx:
    def __init__(self, cfg=None):
        self._cfg = dict(cfg or {"readOnly": False, "autoReply": False})
        self.tools = {}
        self.pets = []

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
        if action == "get_group_list":
            return {"status": "ok", "retcode": 0, "data": [
                {"group_id": 1140632304, "group_name": "测试群", "member_count": 8}]}
        return {"status": "ok", "retcode": 0, "data": {}}


def group_event():
    return {
        "post_type": "message", "message_type": "group",
        "group_id": 1140632304, "user_id": 2946914683, "self_id": 3447546178,
        "time": 1797510704,
        "sender": {"nickname": "blue.", "card": "蓝", "user_id": 2946914683},
        "raw_message": "[CQ:at,qq=3447546178] [CQ:image,file=x.jpg]",
        "message": [
            {"type": "at", "data": {"qq": "3447546178"}},
            {"type": "image", "data": {"file": "x.jpg"}},
        ],
        "message_id": "gimg1",
    }


def private_event():
    return {
        "post_type": "message", "message_type": "private",
        "user_id": 2946914683, "self_id": 3447546178, "time": 1797510575,
        "sender": {"nickname": "blue.", "user_id": 2946914683},
        "raw_message": "在吗",
        "message": [{"type": "text", "data": {"text": "在吗"}}],
        "message_id": "p1",
    }


def main():
    # ---- 行为：来源标注 + 占位 ------------------------------------------
    qq = load("qq_plugin_v214", PLUGIN)
    ctx = FakeCtx()
    qq.setup(ctx)

    # 第一条触发群名后台刷新；等待后第二条应带群名
    r1 = ctx.handler("/", group_event())
    assert r1.get("ok"), r1
    time.sleep(0.6)
    r2 = ctx.handler("/", group_event())
    assert r2.get("ok"), r2
    assert len(ctx.pets) == 2, "占位消息不应被 no-text 丢弃"

    gp = ctx.pets[-1]
    assert gp["mentionMe"] is True, "at 自己必须识别为 mentionMe"
    assert "[图片]" in gp["text"] and "@我" in gp["text"], gp["text"]
    assert gp["time"] == 1797510704, "OneBot 事件 time 应透传"
    label = gp["sourceLabel"]
    assert "测试群" in label and "1140632304" in label and "蓝" in label, label
    assert gp["groupName"] == "测试群" and gp["groupId"] == "1140632304"

    ctx.handler("/", private_event())
    pp = ctx.pets[-1]
    plabel = pp["sourceLabel"]
    assert "私聊" in plabel and "blue." in plabel and "2946914683" in plabel, plabel
    print("[1] 群/私聊来源标签、事件时间、图片@占位均正确")

    # 纯文本 CQ 字符串形态也能转占位
    t = qq._text_of({"raw_message": "[CQ:image,file=a.jpg]"}, "3447546178")
    assert "[图片]" in t, t
    print("[2] 字符串 CQ 码占位转换正确")

    # ---- 路由：inbox_ack 免确认，发送仍确认 ------------------------------
    router = load("router_v214", ROUTER)
    assert "inbox_ack" not in router.UI_CONFIRM, "inbox_ack 不应再弹 UI 确认卡"
    assert "px_qq_send" in router.PLUGIN_CONFIRM, "QQ 发送确认不能被移除"
    assert "qq_send" in router.PLUGIN_CONFIRM
    print("[3] inbox_ack 免确认；px_qq_send 仍需发送确认")

    # ---- 主程序：不再向模型声明 inbox_ack 工具，提示用真实工具名 ----------
    main_src = MAIN.read_text(encoding="utf-8")
    assert "'name': 'inbox_ack'" not in main_src, "inbox_ack 工具 schema 应移除"
    assert "'name': 'inbox_read'" not in main_src, "值守不再依赖 inbox_read 工具"
    assert "px_qq_send" in main_src, "运行时提示必须使用带 px_ 前缀的真实工具名"
    print("[4] Agent 工具声明与 QQ 运行时提示已更新")

    # ---- 前端：自动收尾、来源渲染、缓存号 --------------------------------
    app_src = APPJS.read_text(encoding="utf-8")
    assert "每一条都要用 inbox_ack" not in app_src, "旧的强制 ack 提示必须删除"
    assert "autoAckInbox" in app_src, "缺少自动收尾函数"
    assert "m.sourceLabel || m.name" in app_src, "值守清单应展示完整来源"
    assert "p.sourceLabel || (p.name" in app_src, "聊天流应优先展示来源标签"
    assert "不要调用 inbox_read/inbox_ack" in app_src
    idx = INDEX.read_text(encoding="utf-8")
    m = re.search(r"app\.js\?b=(\d+)", idx)
    assert m and int(m.group(1)) >= 293, "app.js 缓存号需递增到 293+"
    print("[5] 前端自动收尾/来源展示/缓存号正确")

    mf = MANIFEST.read_text(encoding="utf-8")
    _vm = re.search(r'"version"\s*:\s*"(\d+)\.(\d+)"', mf)
    assert _vm and (int(_vm.group(1)), int(_vm.group(2))) >= (1, 5), "QQ manifest 版本应 >= 1.5"

    print("V214_QQ_SOURCE_CHECK_OK")


if __name__ == "__main__":
    main()
