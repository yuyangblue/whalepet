# -*- coding: utf-8 -*-
"""跑代码插件（v129）。来源参考：Open Interpreter 的「让模型写代码、本机执行、把结果读回去」。

刻意收紧：
  · 默认不执行，要在插件设置里打开「允许真的执行」；
  · 每次写一个临时 .py，cwd 指到临时目录，20 秒超时；
  · 只给 stdout/stderr，最多 2000 字，不返回整个环境。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time


def _find_python(cfg_value=""):
    if cfg_value and os.path.exists(cfg_value):
        return cfg_value
    for name in ("python", "python3", "py"):
        p = shutil.which(name)
        if p:
            return p
    # 冻结成 exe 后 sys.executable 是鲸鱼娘自己，不能用
    if not getattr(sys, "frozen", False) and sys.executable:
        return sys.executable
    # 常见安装位置兜底
    for base in (os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python"),
                 r"C:\Python313", r"C:\Python312"):
        if not os.path.isdir(base):
            continue
        for sub in sorted(os.listdir(base), reverse=True):
            exe = os.path.join(base, sub, "python.exe")
            if os.path.isfile(exe):
                return exe
    return ""


def setup(ctx):
    def run(a):
        if not ctx.get_cfg().get("allowRun"):
            return {"ok": False, "summary": "插件设置里还没打开「允许真的执行」，先在「更多 › 插件」里勾上"}
        code = str(a.get("code") or "")
        if not code.strip():
            return {"ok": False, "summary": "没给代码"}
        if len(code) > 20000:
            return {"ok": False, "summary": "代码太长（超过 2 万字符）"}
        py = _find_python(str(ctx.get_cfg().get("python") or ""))
        if not py:
            return {"ok": False, "summary": "本机没找到 python，可以在插件设置里填解释器路径"}
        try:
            timeout = max(3, min(60, int(a.get("timeout") or 20)))
        except Exception:
            timeout = 20
        tmpdir = tempfile.mkdtemp(prefix="whale_run_")
        path = os.path.join(tmpdir, "run.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write(code)
        t0 = time.time()
        try:
            r = subprocess.run([py, "-u", path], cwd=tmpdir, capture_output=True,
                               timeout=timeout, creationflags=0x08000000)
            out = (r.stdout or b"").decode("utf-8", "replace").strip()
            err = (r.stderr or b"").decode("utf-8", "replace").strip()
        except subprocess.TimeoutExpired:
            return {"ok": False, "summary": "跑了 %d 秒还没结束，已经掐掉（可能死循环或在等输入）" % timeout}
        except Exception as e:      # noqa: BLE001
            return {"ok": False, "summary": "起不来：%s" % str(e)[:120]}
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        ms = int((time.time() - t0) * 1000)
        cap = 2000
        body = ""
        if out:
            body += out[:cap]
            if len(out) > cap:
                body += "\n…（输出 %d 字，截断）" % len(out)
        if err:
            body += ("\n" if body else "") + "[stderr] " + err[:800]
        if not body:
            body = "（没有任何输出，退出码 %d）" % r.returncode
        return {"ok": r.returncode == 0,
                "summary": "%dms，退出码 %d\n%s" % (ms, r.returncode, body)}

    ctx.register_tool("code_run", "在本机跑一小段 Python，把 stdout/stderr 读回来（默认关闭，需先开启）", {
        "type": "object", "properties": {
            "code": {"type": "string", "description": "要执行的 Python 代码"},
            "timeout": {"type": "integer", "description": "最长多少秒，默认 20"}},
        "required": ["code"]}, run)
