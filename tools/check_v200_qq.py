# -*- coding: utf-8 -*-
"""v200 QQ 只读巡检离线探针。

不触网：FakeCtx 拦截 http_post/run_http，只验工具注册面、回话回调挂载、
只读分支与配置默认值。真实 LLOneBot 连通、空间抓取留真机回归。
"""
import importlib.util
import json
import sys
from pathlib import Path

PET = Path(__file__).resolve().parent.parent
QQ_DIR = PET / "plugins" / "qq"
spec = importlib.util.spec_from_file_location("qq_plugin", QQ_DIR / "plugin.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

fail = []


def check(name, cond, detail=""):
    print(("PASS" if cond else "FAIL"), name, detail)
    if not cond:
        fail.append(name)


class FakeCtx:
    def __init__(self, cfg):
        self.cfg = dict(cfg)
        self.tools = {}
        self.reply_fn = None
        self.posts = []
        self.http_ports = []

    def get_cfg(self):
        return self.cfg

    def set_cfg(self, d):
        self.cfg.update(d or {})

    def http_post(self, url, body=None, headers=None, timeout=10):
        self.posts.append((url, body or {}))
        if url.endswith("get_login_info"):
            return {"status": "ok", "data": {"user_id": "123456", "nickname": "我"}}
        if url.endswith("get_cookies"):
            return {"status": "ok", "data": {"cookies": "skey=abc", "bkn": "98765"}}
        return {"status": "ok", "data": {"messages": []}}

    def run_http(self, port, handler):
        self.http_ports.append(port)
        return port

    def on_reply(self, fn):
        self.reply_fn = fn

    def register_tool(self, name, desc, params, fn):
        self.tools[name] = fn


# manifest 校验
mf = json.loads((QQ_DIR / "plugin.json").read_text(encoding="utf-8"))
check("manifest 含 readOnly/hideSend", {c["key"] for c in mf["config"]} >= {"readOnly", "hideSend"})
check("manifest 默认只读", next(c for c in mf["config"] if c["key"] == "readOnly")["default"] is True)

# 默认只读分支
ro = FakeCtx(mod.DEFAULTS)
spec.loader.exec_module(mod)  # 重置闭包
mod.setup(ro)
check("只读不注册 qq_send", "qq_send" not in ro.tools)
check("已砍 qq_recent", "qq_recent" not in ro.tools)
check("读取工具在册", {"qq_status", "qq_friends", "qq_groups", "qq_history", "qq_qzone"} <= set(ro.tools))
check("只读不挂回话回调", ro.reply_fn is None)

# 非只读分支
rw = FakeCtx({**mod.DEFAULTS, "readOnly": False})
mod.setup(rw)
check("非只读注册 qq_send", "qq_send" in rw.tools)
check("非只读挂回话回调", rw.reply_fn is not None)

# 黑名单/白名单在源码层落地
src = (QQ_DIR / "plugin.py").read_text(encoding="utf-8")
for bad in ("mark_msg_as_read", "mark_private_msg_as_read", "mark_group_msg_as_read"):
    check("黑名单含 " + bad, bad in src)
check("get_cookies 带 domain", '"domain": "qzone.qq.com"' in src)
check("优先用 p_skey 算 g_tk", "g_tk = str(gtk(skey)) if skey else str(bkn" in src)

print("\n%s" % ("全部通过" if not fail else "失败：%s" % fail))
sys.exit(1 if fail else 0)
