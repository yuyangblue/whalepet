# -*- coding: utf-8 -*-
"""截图识图插件（v232）。

三件事：
  · px_shot     抓屏/抓窗口存 PNG（全屏、指定矩形、或按标题抓某个窗口）
  · px_shot_see 用当前配置的 DeepSeek 视觉模型看图/截图：认画面、界面、图表和文字
  · px_shot_ocr 用 Windows 自带 OCR 只读 PNG 里的字（不联网，当视觉模型不可用时的回退）

为什么不是「读朋友圈接口」：朋友圈、QQ 空间都没有公开接口，只能拿登录态去爬，
风控和封号风险都在用户账号上。截图识图是同一件事的低风险版本——素材由用户给。
抓窗口用 PrintWindow，窗口被挡住、甚至被移到屏幕外（测试模式）也能抓到。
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

U32 = ctypes.windll.user32
SH = Path(__file__).resolve().parent


def _ps_exe():
    """必须是 Windows PowerShell 5.1：pwsh 7 里 WinRT 反射会直接报不支持。"""
    p = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
    return p if os.path.exists(p) else "powershell.exe"


PS = _ps_exe()


def _run(args, timeout=25):
    """调 Windows PowerShell 跑脚本，返回 (ok, text)。"""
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


def _tidy(txt):
    """OCR 会把中文按字拆开加空格，这里把汉字之间的空格收掉。"""
    txt = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", txt)
    txt = re.sub(r"[ \t]{2,}", " ", txt)
    return "\n".join(line.strip() for line in txt.splitlines() if line.strip())


def setup(ctx):
    state = {"last": ""}

    def outdir():
        d = str(ctx.get_cfg().get("dir") or "").strip()
        if d:
            p = Path(d).expanduser()
        else:
            p = Path.home() / "Pictures" / "WhalePetShots"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def prune(d, keep):
        try:
            keep = max(3, min(200, int(keep or 30)))
        except Exception:
            keep = 30
        files = sorted(d.glob("shot-*.png"), key=lambda x: x.stat().st_mtime, reverse=True)
        for f in files[keep:]:
            try:
                f.unlink()
            except Exception:
                pass

    def shot(a):
        d = outdir()
        mode = str(a.get("mode") or "screen").lower()
        path = d / ("shot-%s.png" % time.strftime("%Y%m%d-%H%M%S"))
        if mode == "window":
            key = str(a.get("title") or "").strip()
            if not key:
                return {"ok": False, "summary": "抓窗口要给了标题关键词"}
            hwnd, title = _window_by_title(key)
            if not hwnd:
                return {"ok": False, "summary": "没找到标题里有「%s」的窗口" % key}
            ok, out = _run(["-File", str(SH / "capture.ps1"), "-Path", str(path),
                            "-Mode", "window", "-Hwnd", str(hwnd)])
            head = "窗口「%s」" % title[:40]
        else:
            args = ["-File", str(SH / "capture.ps1"), "-Path", str(path), "-Mode", "region",
                    "-Left", str(int(a.get("x") or 0)), "-Top", str(int(a.get("y") or 0)),
                    "-Width", str(int(a.get("w") or 0)), "-Height", str(int(a.get("h") or 0))]
            if mode == "screen" or not (a.get("w") and a.get("h")):
                args = ["-File", str(SH / "capture.ps1"), "-Path", str(path), "-Mode", "screen"]
            ok, out = _run(args)
            head = "整屏" if mode == "screen" or not a.get("w") else "区域"
        if not ok or not path.is_file():
            return {"ok": False, "summary": "截图失败：%s" % out[:160]}
        prune(d, ctx.get_cfg().get("keep"))
        state["last"] = str(path)
        size = path.stat().st_size
        return {"ok": True, "summary": "%s 已存到 %s（%s，%d KB）" % (
            head, path, out.replace("OK ", "").strip(), size // 1024)}

    def target_path(a):
        p = str(a.get("path") or "").strip()
        if not p:
            p = state["last"]
            if not p:
                d = outdir()
                files = sorted(d.glob("shot-*.png"), key=lambda x: x.stat().st_mtime, reverse=True)
                p = str(files[0]) if files else ""
        return p

    def shot_see(a):
        p = target_path(a)
        if not p:
            return {"ok": False, "summary": "还没有截图可看，先截一张"}
        fp = Path(p).expanduser()
        if not fp.is_file():
            return {"ok": False, "summary": "图片不存在：%s" % fp}
        try:
            cap = max(200, min(12000, int(a.get("max") or 4000)))
        except Exception:
            cap = 4000
        try:
            mt = max(128, min(3000, int(a.get("max_tokens") or 900)))
        except Exception:
            mt = 900
        prompt = str(a.get("prompt") or "").strip() or (
            "请仔细看这张图片/截图：先概括画面内容；如果是界面截图，请说明是什么界面、"
            "有哪些关键信息，并把重要的文字和数字读出来。")
        if not hasattr(ctx, "vision"):
            return {"ok": False, "summary": "这个版本还没有接入视觉模型，请更新桌宠"}
        r = ctx.vision([str(fp)], prompt, max_tokens=mt)
        if not isinstance(r, dict):
            return {"ok": False, "summary": "识图没有返回结果"}
        if not r.get("ok"):
            return {"ok": False, "summary": "DeepSeek 识图失败：%s" % str(
                r.get("summary") or r.get("err") or "未知错误")[:240]}
        text = str(r.get("text") or "").strip()
        if not text:
            return {"ok": False, "summary": "DeepSeek 识图没返回内容"}
        more = "" if len(text) <= cap else "\n…（共 %d 字，只给前 %d 字）" % (len(text), cap)
        return {"ok": True, "summary": "%s（DeepSeek 识图 · %s）：\n%s%s" % (
            fp.name, r.get("model") or "视觉模型", text[:cap], more)}

    def shot_ocr(a):
        p = target_path(a)
        if not p:
            return {"ok": False, "summary": "还没有截图可读，先截一张"}
        fp = Path(p).expanduser()
        if not fp.is_file():
            return {"ok": False, "summary": "图片不存在：%s" % fp}
        try:
            cap = max(200, min(20000, int(a.get("max") or 3000)))
        except Exception:
            cap = 3000
        fd, outpath = tempfile.mkstemp(prefix="whale_ocr_", suffix=".txt")
        os.close(fd)
        outf = Path(outpath)
        ok, out = _run(["-File", str(SH / "ocr.ps1"), "-Path", str(fp), "-Out", str(outf)], timeout=30)
        if not ok:
            return {"ok": False, "summary": "OCR 失败：%s" % out[:160]}
        try:
            out = outf.read_text(encoding="utf-8", errors="replace").strip()
        except Exception:
            pass
        finally:
            try:
                outf.unlink()
            except Exception:
                pass
        if out.startswith("ERR "):
            return {"ok": False, "summary": "OCR 失败：%s" % out[4:][:160]}
        lang = ""
        lines = out.splitlines()
        if lines and lines[0].startswith("LANG "):
            lang = lines[0][5:].strip()
            lines = lines[1:]
        text = _tidy("\n".join(lines))
        if not text.strip():
            return {"ok": True, "summary": "%s 里没认出文字（空白或纯图）" % fp.name}
        more = "" if len(text) <= cap else "\n…（共 %d 字，只给前 %d 字）" % (len(text), cap)
        return {"ok": True, "summary": "%s（%s）认出 %d 字：\n%s%s" % (
            fp.name, lang or "系统语言", len(text), text[:cap], more)}

    ctx.register_tool("shot", "截屏或抓某个窗口存成 PNG（窗口被挡住/在屏幕外也能抓）", {
        "type": "object", "properties": {
            "mode": {"type": "string", "enum": ["screen", "region", "window"],
                     "description": "screen=整屏，region=指定矩形，window=按标题抓窗口"},
            "title": {"type": "string", "description": "window 模式下窗口标题的一段"},
            "x": {"type": "integer", "description": "region 模式左上角 X"},
            "y": {"type": "integer", "description": "region 模式左上角 Y"},
            "w": {"type": "integer", "description": "region 模式宽"},
            "h": {"type": "integer", "description": "region 模式高"}},
        "required": []}, shot)
    ctx.register_tool("shot_see", (
        "用当前配置的 DeepSeek 视觉模型看图/截图：理解画面内容、界面、图表，并读出文字。"
        "要看截图或图片内容时优先用这个；不传路径就看最近一张截图。"), {
        "type": "object", "properties": {
            "path": {"type": "string", "description": "图片路径，留空=最近一张截图"},
            "prompt": {"type": "string", "description": "特别想问什么/看什么，可空"},
            "max": {"type": "integer", "description": "最多返回多少字，默认 4000"},
            "max_tokens": {"type": "integer", "description": "视觉模型最大输出 token，默认 900"}},
        "required": []}, shot_see)
    ctx.register_tool("shot_ocr", (
        "用 Windows 系统 OCR 只读截图里的纯文字（不联网、不认画面；"
        "只要快速抄文字或 DeepSeek 识图不可用时用；要看图请用 shot_see）"), {
        "type": "object", "properties": {
            "path": {"type": "string", "description": "PNG 路径，留空=最近一张截图"},
            "max": {"type": "integer", "description": "最多返回多少字，默认 3000"}},
        "required": []}, shot_ocr)
