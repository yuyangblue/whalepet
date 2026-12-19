# -*- coding: utf-8 -*-
"""v212 插件速览系统注入离线自检（隔离 APPDATA，不联网、不启用插件、不弹窗）。

背景：用户问「QQ 插件是什么」时模型答不上来。根因是插件实时状态只在模型主动
调 plugin_list 时可见。修复：_agent_worker 注入 _plugin_briefing 系统段。
"""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_tmp = tempfile.mkdtemp(prefix="whale_v212_brief_")
os.environ["APPDATA"] = _tmp
os.environ["LOCALAPPDATA"] = _tmp

import main as M  # noqa: E402
from plugins import PluginHost  # noqa: E402


class FakeHost:
    def __init__(self, qq_on=False):
        self.qq_on = qq_on

    def status(self):
        return {"loadedCount": 1 if self.qq_on else 0, "items": [{
            "id": "qq", "name": "QQ 只读巡检", "desc": "只读 QQ 消息与空间",
            "version": "1.3", "kind": "im", "on": self.qq_on,
            "loaded": self.qq_on, "valid": True, "error": "",
            "tools": ["px_qq_status"] if self.qq_on else [],
            "ports": [8720] if self.qq_on else [],
            "cfg": {"token": "SECRET-SHOULD-NOT-LEAK"},
        }]}


def main():
    assert str(M.APP_VERSION).startswith("v2"), M.APP_VERSION
    api = M.Api()

    # 1. 宿主没起来：返回空串，注入也不炸
    M.PLUGIN_HOST = None
    assert api._plugin_briefing() == ""
    msgs = [{"role": "user", "content": "在吗"}]
    api._inject_system_block(msgs, "")
    assert len(msgs) == 1 and msgs[0]["role"] == "user"
    print("[1] PLUGIN_HOST=None 时安全跳过")

    # 2. 真实内置插件目录：能列出 qq 与 QQ 前置引导（默认关闭）
    host = PluginHost([ROOT / "plugins"], pathlib.Path(_tmp) / "plugins.json",
                      log=lambda *a, **k: None)
    host.discover()
    M.PLUGIN_HOST = host
    brief = api._plugin_briefing()
    for token in ("qq", "QQ 只读巡检", "未启用", "LLOneBot", "NapCat",
                  "3000", "8720", "plugin_set", "不要回答“没有 QQ 功能”"):
        assert token in brief, "速览缺少：%s\n%s" % (token, brief)
    # 只取清单字段，不泄露配置（真实默认 token 为空；用 FakeHost 再验密钥）
    print("[2] 真实插件速览含 qq 用途/前置/启用引导，长度 %d 字" % len(brief))

    # 3. 关闭态才给“当前关闭”专门段；开启后不出现
    M.PLUGIN_HOST = FakeHost(qq_on=False)
    off = api._plugin_briefing()
    assert "当前是关闭状态" in off and "SECRET-SHOULD-NOT-LEAK" not in off, off
    M.PLUGIN_HOST = FakeHost(qq_on=True)
    on = api._plugin_briefing()
    assert "当前是关闭状态" not in on, on
    assert "已启用" in on and "SECRET-SHOULD-NOT-LEAK" not in on
    print("[3] 开/关态文案正确，且不泄露 cfg.token")

    # 4. 注入：已有 system 追加（不改写原内容）；无 system 插到最前。
    #    worker 用 [dict(m) for m in messages] 浅拷贝，注入只改副本，不回写调用方历史。
    sysmsg = {"role": "system", "content": "你是鲸鱼娘"}
    usr = {"role": "user", "content": "QQ 插件是什么"}
    origin_sys_content = sysmsg["content"]
    msgs = [dict(m) for m in (sysmsg, usr)]
    api._inject_system_block(msgs, off)
    assert msgs[0]["role"] == "system"
    assert msgs[0]["content"].startswith("你是鲸鱼娘")
    assert "本机插件清单" in msgs[0]["content"]
    assert msgs[1]["content"] == usr["content"] and len(msgs) == 2
    assert sysmsg["content"] == origin_sys_content, "浅拷贝边界被破坏，回写了原始 system"

    msgs2 = [dict(usr)]
    api._inject_system_block(msgs2, off)
    assert len(msgs2) == 2 and msgs2[0]["role"] == "system"
    assert msgs2[1]["content"] == usr["content"]
    print("[4] system 合并/前插/浅拷贝不污染原消息均正确")

    # 5. 状态实时：同一 api 切换宿主后速览随之变化（每轮现取，不缓存）
    M.PLUGIN_HOST = FakeHost(qq_on=False)
    assert "未启用" in api._plugin_briefing()
    M.PLUGIN_HOST = FakeHost(qq_on=True)
    assert "已启用" in api._plugin_briefing()
    print("[5] 插件状态每轮实时读取")

    print("V212_BRIEF_CHECK_OK")


if __name__ == "__main__":
    main()
