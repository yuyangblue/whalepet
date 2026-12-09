# -*- coding: utf-8 -*-
"""微信插件（v131）：只读截图识字 + 通用 HTTP 转发口。

微信 4.2.x 的现状（2026-12 调研）：
  · WeChatFerry / wcferry 只钩 3.9.12.x，明确不支持 4.x
  · chatlog 能读 3.x/4.x 的库，但提取密钥只支持 Windows < 4.0.3.36
  · wxauto4 的免费档到 4.1.x，且靠 UIA 操作界面
所以没有「登录态直接读消息」这条路。这里走零注入：

  ① wx_status / wx_read —— 抓微信窗口截图（PrintWindow，挡住了也能抓），
     再用 Windows 自带 OCR 读文字。只读、不注入、不发消息；语音/图片/红包读不出来。
  ② 转发口 —— 你有 wechaty 或别的适配器能 POST 「谁说了什么」，就转进来；
     回话 POST 到你填的 replyUrl。账号安全都在你自己的机器人里。

默认 autoReply=false：消息只进信箱，由值守决定要不要叫醒人（v131）。
"""
from __future__ import annotations

import ctypes
import os
import re
import subprocess
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

DEFAULTS = {"port": 8730, "replyUrl": "", "token": "", "autoReply": False,
            "title": "微信", "max": 1200}

U32 = ctypes.windll.user32
SH = Path(__file__).resolve().parent
SHOT = SH.parent / "shot"          # capture.ps1 / ocr.ps1 在截图插件里

# 只读时各区域在窗口里的相对位置：左边是会话列表，右边是聊天区
AREAS = {"all": "0,0,1,1",
         "list": "0,0.10,0.34,0.88",
         "chat": "0.34,0.10,0.66,0.78"}


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def _cfg(ctx):
    c = dict(DEFAULTS)
    c.update(ctx.get_cfg() or {})
    return c


def _ps_exe():
    """必须是 Windows PowerShell 5.1：pwsh 7 里 WinRT 反射会直接报不支持。"""
    p = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
    return p if os.path.exists(p) else "powershell.exe"


PS = _ps_exe()


def _run(args, timeout=30):
    try:
        r = subprocess.run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass"] + args,
                           capture_output=True, timeout=timeout,
                           creationflags=0x08000000)
    except Exception as e:      # noqa: BLE001
        return False, str(e)[:160]
    out = ((r.stdout or b"") + (r.stderr or b"")).decode("utf-8", "replace").strip()
    return r.returncode == 0, out


def _window_by_title(key):
    key = key.lower()
    hit = []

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
        if t and key in t.lower():
            hit.append((hwnd, t))
            return False
        return True

    U32.EnumWindows(cb, 0)
    return hit[0] if hit else (None, "")


def _rect(hwnd):
    r = RECT()
    if not U32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    return r.left, r.top, max(1, r.right - r.left), max(1, r.bottom - r.top)


def _tidy(txt):
    """OCR 会把中文按字拆开加空格，这里把汉字之间的空格收掉。"""
    txt = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", txt)
    txt = re.sub(r"[ \t]{2,}", " ", txt)
    return "\n".join(line.strip() for line in txt.splitlines() if line.strip())


def _ocr(png):
    fd, outpath = tempfile.mkstemp(prefix="whale_wx_", suffix=".txt")
    os.close(fd)
    outf = Path(outpath)
    try:
        ok, out = _run(["-File", str(SHOT / "ocr.ps1"), "-Path", str(png), "-Out", str(outf)])
        if not ok:
            return "", "OCR 失败：%s" % out[:120]
        try:
            text = outf.read_text(encoding="utf-8", errors="replace").strip()
        except Exception:
            text = ""
    finally:
        try:
            outf.unlink()
        except Exception:
            pass
    if text.startswith("ERR "):
        return "", "OCR 失败：%s" % text[4:][:120]
    lines = text.splitlines()
    if lines and lines[0].startswith("LANG "):
        lines = lines[1:]
    return _tidy("\n".join(lines)), ""


def setup(ctx):
    cfg = _cfg(ctx)
    state = {"last": ""}
    reply_url = str(cfg.get("replyUrl") or "").strip()
    token = str(cfg.get("token") or "").strip()
    hdr = {"Authorization": "Bearer " + token} if token else {}

    def outdir():
        d = str(_cfg(ctx).get("dir") or "").strip()
        p = Path(d).expanduser() if d else Path.home() / "Pictures" / "WhalePetShots"
        p.mkdir(parents=True, exist_ok=True)
        return p

    # ---- 转发口 ----
    def send(to, text):
        if not reply_url:
            return False
        r = ctx.http_post(reply_url, {"to": to, "text": str(text)}, headers=hdr, timeout=8)
        return bool((r or {}).get("ok", True))

    def handler(path, body, headers):
        if token:
            got = str(headers.get("Authorization") or headers.get("authorization") or "")
            if not got.lower().startswith("bearer ") or got[7:].strip() != token:
                return {"ok": False, "err": "token 不对"}
        # 兼容几种常见字段名，省得机器人那边再包一层
        text = str(body.get("text") or body.get("content") or body.get("msg") or "").strip()
        who = str(body.get("from") or body.get("wxid") or body.get("sender") or "")
        name = str(body.get("name") or body.get("nickname") or who)
        if not text:
            return {"ok": True, "skip": "no-text"}
        ctx.to_pet({"src": "wx", "from": who, "name": name, "text": text[:400],
                    "to": who, "reply": bool(_cfg(ctx).get("autoReply", False))})
        return {"ok": True, "got": text[:60]}

    port = int(cfg.get("port") or 8730)
    real = ctx.run_http(port, handler)
    if real != port:
        ctx.set_cfg({"port": real})
    ctx.on_reply(send)

    def tool_send(args):
        to = str(args.get("to") or "")
        text = str(args.get("text") or "").strip()
        if not (to and text):
            return {"ok": False, "summary": "收件人或内容为空"}
        ok = send(to, text)
        return {"ok": bool(ok), "summary": ("已发到微信：" + text[:40]) if ok else "回话地址没填或没连通"}

    ctx.register_tool(
        "wx_send",
        "往微信发一条消息。用户说「微信上告诉他…」时用。",
        {"type": "object", "properties": {
            "to": {"type": "string", "description": "对方的 wxid 或备注名"},
            "text": {"type": "string", "description": "要发的内容"},
        }, "required": ["to", "text"]},
        tool_send)

    # ---- 只读：窗口截图 + OCR ----
    def _win(key):
        return _window_by_title(str(key or _cfg(ctx).get("title") or "微信").strip() or "微信")

    def tool_status(args):
        hwnd, title = _win(args.get("title"))
        if not hwnd:
            return {"ok": False,
                    "summary": ("没找到标题里带「%s」的窗口。微信是不是最小化到托盘了？"
                                "点开主窗口再试。" % str(args.get("title") or _cfg(ctx).get("title") or "微信"))}
        r = _rect(hwnd)
        size = ("%dx%d @ (%d,%d)" % (r[2], r[3], r[0], r[1])) if r else "位置读不到"
        return {"ok": True,
                "summary": ("微信窗口在：标题「%s」，%s。" % (title[:40], size)
                            + "只读模式可用：抓窗口截图 + 系统 OCR，不注入、不发消息；"
                              "语音/图片/红包读不出来。")}

    def tool_read(args):
        area = str(args.get("area") or "list").lower()
        if area not in AREAS:
            area = "list"
        hwnd, title = _win(args.get("title"))
        if not hwnd:
            return {"ok": False,
                    "summary": "没找到微信窗口（最小化到托盘就读不到），点开主窗口再试"}
        if not (SHOT / "capture.ps1").is_file() or not (SHOT / "ocr.ps1").is_file():
            return {"ok": False, "summary": "截图插件（shot）被删了，wx 读不了画面；把 shot 插件装回来"}
        d = outdir()
        png = d / ("wx-%s.png" % time.strftime("%Y%m%d-%H%M%S"))
        ok, out = _run(["-File", str(SHOT / "capture.ps1"), "-Path", str(png),
                        "-Mode", "window", "-Hwnd", str(hwnd), "-CutFrac", AREAS[area]])
        text, err = ("", "")
        if ok and png.is_file():
            text, err = _ocr(png)
        # 微信 4.x 是 GPU 合成的：PrintWindow 会返回 ERR 或黑图，没读到字就退回屏幕拷贝
        if not text.strip():
            r = _rect(hwnd)
            if r and r[0] + r[2] > 0 and r[1] + r[3] > 0:
                ok2, out2 = _run(["-File", str(SHOT / "capture.ps1"), "-Path", str(png),
                                  "-Mode", "region", "-Left", str(r[0]), "-Top", str(r[1]),
                                  "-Width", str(r[2]), "-Height", str(r[3]),
                                  "-CutFrac", AREAS[area]])
                if ok2 and png.is_file():
                    text, err = _ocr(png)
                    ok = True
                elif out2:
                    out = out2
        for f in sorted(d.glob("wx-*.png"), key=lambda x: x.stat().st_mtime, reverse=True)[5:]:
            try:
                f.unlink()
            except Exception:
                pass
        if not ok:
            return {"ok": False, "summary": "抓微信窗口失败：%s" % out[:140]}
        if err:
            return {"ok": False, "summary": err}
        if not text.strip():
            return {"ok": True,
                    "summary": ("「%s」区域没认出文字：可能窗口最小化/被折叠，或这块全是图。"
                                "把微信主窗口露出来再看。" % area)}
        cap = int(args.get("max") or _cfg(ctx).get("max") or 1200)
        cap = max(200, min(4000, cap))
        more = "" if len(text) <= cap else "\n…（共 %d 字，只给前 %d）" % (len(text), cap)
        return {"ok": True,
                "summary": "微信「%s」区域 OCR %d 字：\n%s%s" % (area, len(text), text[:cap], more)}

    ctx.register_tool("wx_status", "看看微信窗口在不在、能不能只读（截图 OCR 方案）", {
        "type": "object", "properties": {}, "required": []}, tool_status)
    ctx.register_tool("wx_read", ("只读微信：抓窗口截图再 OCR 出文字。area=list 会话列表、"
                                  "chat 当前聊天区、all 整个窗口。语音/图片读不出来。"), {
        "type": "object", "properties": {
            "area": {"type": "string", "enum": ["list", "chat", "all"],
                     "description": "默认 list（左边会话列表，看谁发了什么）"},
            "title": {"type": "string", "description": "窗口标题关键词，默认用配置里的"},
            "max": {"type": "integer", "description": "最多返回多少字，默认 1200"}},
        "required": []}, tool_read)
