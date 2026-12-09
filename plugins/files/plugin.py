# -*- coding: utf-8 -*-
"""本地文件插件（v129）。参考 MCP 的 server-filesystem：只在自己家里动手。

三条硬规矩：
  1. 路径必须落在用户目录（Path.home）下面，Windows / Program Files 一律拒绝；
  2. 写只写文本，二进制扩展名直接挡；
  3. 删除不是真删，是挪进 %APPDATA%\\WhalePet\\trash，后悔还能捡回来。
"""
from __future__ import annotations

import fnmatch
import os
import shutil
import time
from pathlib import Path

HOME = Path.home()
TRASH = Path(os.environ.get("APPDATA") or HOME) / "WhalePet" / "trash"
DENY_DIRS = [Path(os.environ.get("SystemRoot") or r"C:\Windows"),
             Path(r"C:\Program Files"), Path(r"C:\Program Files (x86)")]
BIN_EXT = {".exe", ".dll", ".msi", ".bat", ".cmd", ".com", ".ps1", ".scr", ".sys", ".lnk"}
SKIP_NAMES = {".git", "node_modules", "__pycache__", ".venv", "dist", "build"}


def _denied(p: Path) -> str:
    try:
        rp = p.resolve()
    except Exception:
        rp = p
    for d in DENY_DIRS:
        try:
            rp.relative_to(d)
            return "不能碰系统目录：%s" % d
        except ValueError:
            pass
    try:
        rp.relative_to(HOME.resolve())
    except ValueError:
        return "只能访问自己的用户目录（%s）下面的文件" % HOME
    return ""


def _fmt_size(n):
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return ("%d %s" % (n, u)) if u == "B" else ("%.1f %s" % (n, u))
        n /= 1024.0
    return "%.1f GB" % n


def _fmt_time(t):
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(t))
    except Exception:
        return ""


def setup(ctx):
    def cfg():
        return ctx.get_cfg()

    def limit():
        try:
            return max(200, int(cfg().get("readLimit") or 4000))
        except Exception:
            return 4000

    def can_write():
        v = cfg().get("writeOn")
        return True if v is None else bool(v)

    def fs_list(a):
        p = Path(str(a.get("dir") or HOME)).expanduser()
        why = _denied(p)
        if why:
            return {"ok": False, "summary": why}
        if not p.is_dir():
            return {"ok": False, "summary": "不是目录：%s" % p}
        try:
            n = max(5, min(200, int(a.get("limit") or 60)))
        except Exception:
            n = 60
        rows, total = [], 0
        for e in sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
            total += 1
            if len(rows) >= n:
                continue
            try:
                st = e.stat()
                size = "" if e.is_dir() else _fmt_size(st.st_size)
                rows.append("%s%s  %s  %s" % ("[D] " if e.is_dir() else "", e.name,
                                              size, _fmt_time(st.st_mtime)))
            except Exception:
                rows.append(e.name)
        head = "%s（%d 项%s）" % (p, total, "，只列前 %d 项" % n if total > n else "")
        return {"ok": True, "summary": head + "\n" + "\n".join(rows) if rows else head + "\n（空）"}

    def fs_read(a):
        p = Path(str(a.get("path") or "")).expanduser()
        if not p.is_file():
            return {"ok": False, "summary": "没有这个文件：%s" % p}
        why = _denied(p)
        if why:
            return {"ok": False, "summary": why}
        if p.suffix.lower() in BIN_EXT:
            return {"ok": False, "summary": "这是二进制/可执行文件，不读内容"}
        try:
            if p.stat().st_size > 8 * 1024 * 1024:
                return {"ok": False, "summary": "文件超过 8MB，先确认要读哪一段"}
            txt = p.read_text(encoding="utf-8", errors="replace")
        except Exception as e:      # noqa: BLE001
            return {"ok": False, "summary": "读失败：%s" % str(e)[:120]}
        cap = limit()
        try:
            if a.get("max"):
                cap = max(200, min(cap, int(a.get("max"))))
        except Exception:
            pass
        body = txt[:cap]
        more = "" if len(txt) <= cap else "\n…（共 %d 字，只给了前 %d 字）" % (len(txt), cap)
        return {"ok": True, "summary": "%s（%s）\n%s%s" % (p.name, _fmt_size(p.stat().st_size), body, more)}

    def fs_find(a):
        root = Path(str(a.get("dir") or HOME)).expanduser()
        why = _denied(root)
        if why:
            return {"ok": False, "summary": why}
        pat = str(a.get("pattern") or "*")
        try:
            n = max(3, min(80, int(a.get("limit") or 20)))
        except Exception:
            n = 20
        hits = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_NAMES]
            rel = Path(dirpath).relative_to(root)
            if len(rel.parts) >= 4:          # 只看四层以内，别把整块盘翻一遍
                dirnames[:] = []
            for f in filenames:
                if fnmatch.fnmatch(f.lower(), pat.lower()) or fnmatch.fnmatch(f, pat):
                    hits.append(str(Path(dirpath) / f))
                    if len(hits) >= n:
                        break
            if len(hits) >= n:
                break
        if not hits:
            return {"ok": True, "summary": "在 %s 里没找到匹配 %s 的文件" % (root, pat)}
        return {"ok": True, "summary": "找到 %d 个：\n%s" % (len(hits), "\n".join(hits))}

    def fs_write(a):
        if not can_write():
            return {"ok": False, "summary": "插件设置里关掉了写文件"}
        p = Path(str(a.get("path") or "")).expanduser()
        why = _denied(p)
        if why:
            return {"ok": False, "summary": why}
        if p.suffix.lower() in BIN_EXT:
            return {"ok": False, "summary": "不往可执行文件里写内容"}
        text = str(a.get("text") or "")
        if not text:
            return {"ok": False, "summary": "没给要写的内容"}
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            mode = "a" if a.get("append") else "w"
            with p.open(mode, encoding="utf-8") as f:
                f.write(text)
            return {"ok": True, "summary": "%s %s：%s（%d 字）" % (
                "追加到" if a.get("append") else "写好", p, _fmt_size(p.stat().st_size), len(text))}
        except Exception as e:      # noqa: BLE001
            return {"ok": False, "summary": "写失败：%s" % str(e)[:120]}

    def fs_trash(a):
        if not can_write():
            return {"ok": False, "summary": "插件设置里关掉了写文件"}
        p = Path(str(a.get("path") or "")).expanduser()
        why = _denied(p)
        if why:
            return {"ok": False, "summary": why}
        if not p.exists():
            return {"ok": False, "summary": "没有这个文件/目录：%s" % p}
        try:
            TRASH.mkdir(parents=True, exist_ok=True)
            dst = TRASH / ("%s_%s" % (p.name, time.strftime("%Y%m%d-%H%M%S")))
            shutil.move(str(p), str(dst))
            return {"ok": True, "summary": "已挪进回收站：%s（想找回就在 %s）" % (p.name, TRASH)}
        except Exception as e:      # noqa: BLE001
            return {"ok": False, "summary": "挪失败：%s" % str(e)[:120]}

    def fs_info(a):
        p = Path(str(a.get("path") or "")).expanduser()
        why = _denied(p)
        if why:
            return {"ok": False, "summary": why}
        if not p.exists():
            return {"ok": False, "summary": "不存在：%s" % p}
        try:
            st = p.stat()
            kind = "目录" if p.is_dir() else "文件"
            extra = ""
            if p.is_dir():
                try:
                    extra = "，共 %d 项" % len(list(p.iterdir()))
                except Exception:
                    pass
            return {"ok": True, "summary": "%s 是%s，%s%s，创建 %s，改动 %s" % (
                p, kind, _fmt_size(st.st_size), extra, _fmt_time(st.st_ctime), _fmt_time(st.st_mtime))}
        except Exception as e:      # noqa: BLE001
            return {"ok": False, "summary": str(e)[:120]}

    ctx.register_tool("fs_list", "列一个目录里的文件和子目录（带大小和改动时间）", {
        "type": "object", "properties": {
            "dir": {"type": "string", "description": "目录绝对路径，留空=用户主目录"},
            "limit": {"type": "integer", "description": "最多列几项，默认 60"}},
        "required": []}, fs_list)
    ctx.register_tool("fs_read", "读一个文本文件的内容（超长会自动截断）", {
        "type": "object", "properties": {
            "path": {"type": "string", "description": "文件绝对路径"},
            "max": {"type": "integer", "description": "最多读多少字，可留空"}},
        "required": ["path"]}, fs_read)
    ctx.register_tool("fs_find", "按文件名在用户目录里找文件（支持 * 通配，四层目录内）", {
        "type": "object", "properties": {
            "pattern": {"type": "string", "description": "文件名模式，例如 *.md、报告*"},
            "dir": {"type": "string", "description": "从哪个目录开始找，留空=主目录"},
            "limit": {"type": "integer", "description": "最多返回几个，默认 20"}},
        "required": ["pattern"]}, fs_find)
    ctx.register_tool("fs_write", "把一段文本写进文件（可追加；只允许用户目录、非二进制）", {
        "type": "object", "properties": {
            "path": {"type": "string", "description": "目标文件绝对路径"},
            "text": {"type": "string", "description": "要写的正文"},
            "append": {"type": "boolean", "description": "true=追加到末尾，false/留空=覆盖"}},
        "required": ["path", "text"]}, fs_write)
    ctx.register_tool("fs_trash", "把文件或目录挪进鲸鱼娘的回收站（不真删，可找回）", {
        "type": "object", "properties": {
            "path": {"type": "string", "description": "要丢弃的文件/目录绝对路径"}},
        "required": ["path"]}, fs_trash)
    ctx.register_tool("fs_info", "查一个文件/目录的大小、时间和类型", {
        "type": "object", "properties": {
            "path": {"type": "string", "description": "路径"}},
        "required": ["path"]}, fs_info)
