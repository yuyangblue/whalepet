# -*- coding: utf-8 -*-
"""v234：QQ 插件里的表情包辅助逻辑（图片地址提取、确认门）离线单测。"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "qq" / "plugin.py"
spec = importlib.util.spec_from_file_location("qq_sticker_under_test", PLUGIN)
qq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qq)


def test_image_urls_from_onebot_segments():
    ev = {"message": [
        {"type": "text", "data": {"text": "看这个"}},
        {"type": "image", "data": {"url": "https://gchat.qpic.cn/a?x=1&amp;y=2", "file": "a.jpg"}},
        {"type": "image", "data": {"file": "base64://AAAA"}},
        {"type": "image", "data": {"url": "not-a-url"}},
    ]}
    urls = qq._image_urls_of(ev)
    assert urls[0] == "https://gchat.qpic.cn/a?x=1&y=2"
    assert "base64://AAAA" in urls
    assert "not-a-url" not in urls


def test_image_urls_from_cq_raw_message():
    ev = {"raw_message": "[CQ:image,file=abc.image,url=https://multimedia.nt.qq.com.cn/x?id=1&amp;rkey=2] 你好"}
    assert qq._image_urls_of(ev) == ["https://multimedia.nt.qq.com.cn/x?id=1&rkey=2"]


def test_sticker_tools_are_gated_by_confirm_policy():
    from agent_tool_router import PLUGIN_CONFIRM

    for name in ("qq_sticker_send", "px_qq_sticker_send", "qq_sticker_add", "px_qq_sticker_add"):
        assert name in PLUGIN_CONFIRM


def test_manifest_has_sticker_config_and_new_version():
    import json
    m = json.loads((ROOT / "plugins" / "qq" / "plugin.json").read_text(encoding="utf-8"))
    assert m["version"] == "1.14"
    keys = {c["key"] for c in m["config"]}
    assert {"stickerWebui", "stickerToken", "llbotExe"} <= keys
