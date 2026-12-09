# -*- coding: utf-8 -*-
"""剪贴板插件（v129）。直接走 Windows 剪贴板 API，不走命令行。

读：OpenClipboard → GetClipboardData(CF_UNICODETEXT) → GlobalLock 取字符串。
写：EmptyClipboard → GlobalAlloc(GMEM_MOVEABLE) → SetClipboardData。

注意：64 位下句柄必须声明 restype，否则 ctypes 按 int 截断，GlobalLock 会拿到 0。
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

U32 = ctypes.windll.user32
K32 = ctypes.windll.kernel32

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

U32.OpenClipboard.argtypes = [wintypes.HWND]
U32.OpenClipboard.restype = wintypes.BOOL
U32.CloseClipboard.restype = wintypes.BOOL
U32.EmptyClipboard.restype = wintypes.BOOL
U32.GetClipboardData.argtypes = [wintypes.UINT]
U32.GetClipboardData.restype = wintypes.HANDLE
U32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
U32.SetClipboardData.restype = wintypes.HANDLE

K32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
K32.GlobalAlloc.restype = wintypes.HGLOBAL
K32.GlobalLock.argtypes = [wintypes.HGLOBAL]
K32.GlobalLock.restype = ctypes.c_void_p
K32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
K32.GlobalUnlock.restype = wintypes.BOOL
K32.GlobalFree.argtypes = [wintypes.HGLOBAL]


def _get():
    if not U32.OpenClipboard(None):
        return None
    try:
        h = U32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return ""
        p = K32.GlobalLock(h)
        if not p:
            return ""
        try:
            return ctypes.wstring_at(p)
        finally:
            K32.GlobalUnlock(h)
    finally:
        U32.CloseClipboard()


def _set(text):
    data = text.encode("utf-16-le")
    size = len(data) + 2
    if not U32.OpenClipboard(None):
        return False
    try:
        U32.EmptyClipboard()
        h = K32.GlobalAlloc(GMEM_MOVEABLE, size)
        if not h:
            return False
        p = K32.GlobalLock(h)
        if not p:
            K32.GlobalFree(h)
            return False
        try:
            ctypes.memmove(p, data, len(data))
        finally:
            K32.GlobalUnlock(h)
        if U32.SetClipboardData(CF_UNICODETEXT, h):
            return True            # 系统接管了这块内存，不用自己 Free
        K32.GlobalFree(h)
        return False
    finally:
        U32.CloseClipboard()


def setup(ctx):
    def clip_get(a):
        try:
            cap = max(100, min(20000, int(ctx.get_cfg().get("maxChars") or 2000)))
        except Exception:
            cap = 2000
        txt = _get()
        if txt is None:
            return {"ok": False, "summary": "剪贴板被别的程序占着，等一下再试"}
        if not txt.strip():
            return {"ok": True, "summary": "剪贴板是空的（或者里面不是文字）"}
        more = "" if len(txt) <= cap else "\n…（共 %d 字，只给前 %d 字）" % (len(txt), cap)
        return {"ok": True, "summary": "剪贴板里有 %d 字：\n%s%s" % (len(txt), txt[:cap], more)}

    def clip_set(a):
        text = str(a.get("text") or "")
        if not text:
            return {"ok": False, "summary": "没给要放进去的内容"}
        ok = _set(text)
        return {"ok": bool(ok), "summary": ("已放进剪贴板（%d 字，去按 Ctrl+V 吧）" % len(text))
                if ok else "写剪贴板失败，可能被别的程序占着"}

    ctx.register_tool("clip_get", "读当前剪贴板里的文字", {
        "type": "object", "properties": {}, "required": []}, clip_get)
    ctx.register_tool("clip_set", "把一段文字放进剪贴板，方便用户直接粘贴", {
        "type": "object", "properties": {
            "text": {"type": "string", "description": "要复制的内容"}},
        "required": ["text"]}, clip_set)
