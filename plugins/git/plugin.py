# -*- coding: utf-8 -*-
"""Git 仓库插件（v129）。读状态、读日志、读 diff，不提交不推送。

没有 git 命令也能活着：工具会直说「本机没装 git」，而不是抛异常。
"""
from __future__ import annotations

import os
import shutil
import subprocess


def _git(*args, cwd=None, timeout=15):
    exe = shutil.which("git")
    if not exe:
        return None, "本机没装 git（PATH 里找不到 git 命令）"
    try:
        r = subprocess.run([exe] + list(args), cwd=cwd, capture_output=True,
                           timeout=timeout, creationflags=0x08000000)
    except Exception as e:      # noqa: BLE001
        return None, str(e)[:120]
    out = (r.stdout or b"").decode("utf-8", "replace")
    err = (r.stderr or b"").decode("utf-8", "replace")
    return (out or err).strip(), None


def setup(ctx):
    def _repo(a):
        p = str(a.get("repo") or os.getcwd())
        if not os.path.isdir(p):
            return None, "目录不存在：%s" % p
        if not os.path.isdir(os.path.join(p, ".git")):
            return None, "这不是 git 仓库（没有 .git）：%s" % p
        return p, None

    def git_status(a):
        p, err = _repo(a)
        if err:
            return {"ok": False, "summary": err}
        out, err = _git("status", "--short", "--branch", cwd=p)
        if err:
            return {"ok": False, "summary": err}
        if not out:
            return {"ok": True, "summary": "%s 工作区是干净的" % p}
        lines = out.split("\n")
        more = "" if len(lines) <= 30 else "\n…（共 %d 行）" % len(lines)
        return {"ok": True, "summary": "%s\n%s%s" % (p, "\n".join(lines[:30]), more)}

    def git_log(a):
        p, err = _repo(a)
        if err:
            return {"ok": False, "summary": err}
        try:
            n = max(1, min(30, int(a.get("limit") or 8)))
        except Exception:
            n = 8
        out, err = _git("log", "--oneline", "-n", str(n), "--decorate", cwd=p)
        if err:
            return {"ok": False, "summary": err}
        return {"ok": True, "summary": "最近 %d 条提交：\n%s" % (n, out)}

    def git_diff(a):
        p, err = _repo(a)
        if err:
            return {"ok": False, "summary": err}
        args = ["diff", "--stat"] + ([str(a.get("file"))] if a.get("file") else [])
        out, err = _git(*args, cwd=p)
        if err:
            return {"ok": False, "summary": err}
        if not out:
            return {"ok": True, "summary": "没有未提交的改动"}
        return {"ok": True, "summary": out[:1500]}

    ctx.register_tool("git_status", "看一个 git 仓库的当前分支和改动文件", {
        "type": "object", "properties": {
            "repo": {"type": "string", "description": "仓库目录，默认当前目录"}},
        "required": []}, git_status)
    ctx.register_tool("git_log", "看 git 仓库最近几条提交", {
        "type": "object", "properties": {
            "repo": {"type": "string", "description": "仓库目录"},
            "limit": {"type": "integer", "description": "几条，默认 8"}},
        "required": []}, git_log)
    ctx.register_tool("git_diff", "看未提交的改动统计（可指定文件）", {
        "type": "object", "properties": {
            "repo": {"type": "string", "description": "仓库目录"},
            "file": {"type": "string", "description": "只看这个文件，可空"}},
        "required": []}, git_diff)
