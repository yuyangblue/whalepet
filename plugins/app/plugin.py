# -*- coding: utf-8 -*-
"""窗口与程序插件（v129）。

参考 MCP 里的 GUI 控制类服务器，但只做「打开」和「切到前面」两件低风险的事，
不投键盘、不点鼠标——那类交给用户自己决定。
"""
from __future__ import annotations

import ctypes
import os
import re
import subprocess
from ctypes import wintypes

U32 = ctypes.windll.user32

SW_RESTORE = 9


def _windows():
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if not U32.IsWindowVisible(hwnd):
            return True
        n = U32.GetWindowTextLengthW(hwnd)
        if n <= 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        U32.GetWindowTextW(hwnd, buf, n + 1)
        t = buf.value.strip()
        if t and t not in ("Program Manager",):
            out.append((hwnd, t))
        return True

    U32.EnumWindows(cb, 0)
    return out


def setup(ctx):
    def app_open(a):
        target = str(a.get("target") or "").strip()
        if not target:
            return {"ok": False, "summary": "没说要开什么"}
        try:
            if re.match(r"^https?://", target, re.I) or target == "":
                os.startfile(target)            # noqa: S606
                return {"ok": True, "summary": "用默认浏览器打开了 %s" % target}
            if os.path.exists(target):
                os.startfile(target)            # noqa: S606
                return {"ok": True, "summary": "打开了 %s" % target}
            # 不是路径就当程序名，交给 shell 去 PATH 里找
            subprocess.Popen(target, shell=True, creationflags=0x08000000)
            return {"ok": True, "summary": "试着启动 %s" % target}
        except Exception as e:      # noqa: BLE001
            return {"ok": False, "summary": "打不开：%s" % str(e)[:120]}

    def app_windows(a):
        try:
            n = max(3, min(40, int(a.get("limit") or 15)))
        except Exception:
            n = 15
        ws = _windows()
        if not ws:
            return {"ok": True, "summary": "现在没有可见窗口"}
        rows = ["%s" % t for _, t in ws[:n]]
        return {"ok": True, "summary": "现在开着 %d 个窗口（列前 %d）：\n%s" % (
            len(ws), len(rows), "\n".join(rows))}

    def app_focus(a):
        key = str(a.get("title") or "").strip().lower()
        if not key:
            return {"ok": False, "summary": "没给窗口标题关键词"}
        hit = None
        for hwnd, t in _windows():
            if key in t.lower():
                hit = (hwnd, t)
                break
        if not hit:
            return {"ok": False, "summary": "没找到标题里有「%s」的窗口" % key}
        hwnd, t = hit
        try:
            U32.ShowWindow(hwnd, SW_RESTORE)
            ok = bool(U32.SetForegroundWindow(hwnd))
            return {"ok": True, "summary": ("切到前面了：" if ok else "找到了但系统不让抢前台，点一下任务栏吧：") + t}
        except Exception as e:      # noqa: BLE001
            return {"ok": False, "summary": str(e)[:120]}

    ctx.register_tool("app_open", "打开一个程序、文件或网址（走系统默认关联）", {
        "type": "object", "properties": {
            "target": {"type": "string", "description": "文件路径 / 网址 / 程序名"}},
        "required": ["target"]}, app_open)
    ctx.register_tool("app_windows", "列出当前开着的窗口标题", {
        "type": "object", "properties": {
            "limit": {"type": "integer", "description": "列几个，默认 15"}},
        "required": []}, app_windows)
    ctx.register_tool("app_focus", "按标题关键词把某个窗口切到前面", {
        "type": "object", "properties": {
            "title": {"type": "string", "description": "窗口标题里的一段，例如「微信」「VSCode」"}},
        "required": ["title"]}, app_focus)
