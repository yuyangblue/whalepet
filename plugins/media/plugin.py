# -*- coding: utf-8 -*-
"""媒体按键插件（v129）：用 keybd_event 打 Windows 媒体键。

不抓播放器状态（那要各家 API），只做「按一下」——用户说「下一首」就按下一首，
播放器自己会响应。简单、通用、没有兼容性坑。
"""
from __future__ import annotations

import ctypes
import time

U32 = ctypes.windll.user32

VK = {
    "play": 0xB3, "pause": 0xB3, "toggle": 0xB3,
    "next": 0xB0, "prev": 0xB1, "stop": 0xB2,
    "vol_up": 0xAF, "vol_down": 0xAE, "mute": 0xAD,
}
LABEL = {
    "play": "播放/暂停", "pause": "播放/暂停", "toggle": "播放/暂停",
    "next": "下一首", "prev": "上一首", "stop": "停止",
    "vol_up": "音量 +", "vol_down": "音量 -", "mute": "静音开关",
}


def _tap(vk, times=1):
    for _ in range(times):
        U32.keybd_event(vk, 0, 0, 0)
        U32.keybd_event(vk, 0, 2, 0)   # KEYEVENTF_KEYUP
        time.sleep(0.05)


def setup(ctx):
    def media_key(a):
        k = str(a.get("key") or "toggle").lower().replace("-", "_")
        if k not in VK:
            return {"ok": False, "summary": "不认识这个键：%s（可用：%s）" % (k, "/".join(VK))}
        try:
            n = max(1, min(10, int(a.get("times") or 1)))
        except Exception:
            n = 1
        _tap(VK[k], n)
        return {"ok": True, "summary": "已按 %s%s" % (LABEL[k], " ×%d" % n if n > 1 else "")}

    ctx.register_tool("media_key", "按一下系统媒体键：播放/暂停、上一首、下一首、音量加减、静音", {
        "type": "object", "properties": {
            "key": {"type": "string", "enum": ["toggle", "next", "prev", "stop",
                                              "vol_up", "vol_down", "mute"],
                    "description": "按键名"},
            "times": {"type": "integer", "description": "按几下，默认 1"}},
        "required": ["key"]}, media_key)
