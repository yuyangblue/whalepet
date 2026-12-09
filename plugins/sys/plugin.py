# -*- coding: utf-8 -*-
"""电脑状态插件（v129）。纯 ctypes + 系统命令，不装第三方库。

参考 Open Interpreter / MCP 的「系统」类能力：让桌宠知道这台机器现在累不累，
而不是张嘴就说「我没事」。
"""
from __future__ import annotations

import ctypes
import csv
import io
import os
import shutil
import subprocess
import time
from ctypes import wintypes

K32 = ctypes.windll.kernel32
K32.GetTickCount64.restype = ctypes.c_ulonglong
U32 = ctypes.windll.user32


class MEMSTAT(ctypes.Structure):
    _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


class POWER(ctypes.Structure):
    _fields_ = [("ACLineStatus", wintypes.BYTE), ("BatteryFlag", wintypes.BYTE),
                ("BatteryLifePercent", wintypes.BYTE), ("SystemStatusFlag", wintypes.BYTE),
                ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]


def _mem():
    m = MEMSTAT()
    m.dwLength = ctypes.sizeof(MEMSTAT)
    if not K32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return None
    return m


def _power():
    p = POWER()
    if not K32.GetSystemPowerStatus(ctypes.byref(p)):
        return None
    return p


def _gb(n):
    return "%.1f GB" % (float(n) / 1024.0 / 1024.0 / 1024.0)


def _cpu_load(sample=0.35):
    """GetSystemTimes 两次采样算占用，不用 psutil。"""
    idle, kern, user = (ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong())

    def snap():
        K32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user))
        return idle.value, kern.value, user.value

    a = snap()
    time.sleep(sample)
    b = snap()
    di, dk, du = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    tot = dk + du
    if tot <= 0:
        return None
    return max(0.0, min(100.0, 100.0 * (tot - di) / tot))


def _uptime():
    ms = K32.GetTickCount64()
    h, m = int(ms // 3600000), int(ms % 3600000 // 60000)
    return "%d 小时 %d 分" % (h, m) if h else "%d 分" % m


def _disks():
    out = []
    for ch in "CDEFGH":
        root = ch + ":\\"
        if not os.path.exists(root):
            continue
        try:
            u = shutil.disk_usage(root)
        except Exception:
            continue
        out.append("%s 剩 %s / 共 %s（%.0f%% 空）" % (root, _gb(u.free), _gb(u.total),
                                               100.0 * u.free / max(1, u.total)))
    return out


def _procs(n=8):
    try:
        r = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True,
                           timeout=8, creationflags=0x08000000)
        txt = r.stdout.decode("gbk", "replace")
    except Exception:
        return []
    rows = []
    for row in csv.reader(io.StringIO(txt)):
        if len(row) < 5:
            continue
        name, pid, _, _, mem = row[0], row[1], row[2], row[3], row[4]
        k = 0
        try:
            k = int("".join(c for c in mem if c.isdigit()))
        except Exception:
            pass
        rows.append((k, name, pid))
    rows.sort(reverse=True)
    return ["%s（PID %s）%s" % (n2, pid, "%.0f MB" % (k / 1024.0)) for k, n2, pid in rows[:n]]


def setup(ctx):
    def sys_info(a):
        m, p = _mem(), _power()
        lines = []
        if m:
            lines.append("内存 %s / %s（已用 %d%%）" % (
                _gb(m.ullTotalPhys - m.ullAvailPhys), _gb(m.ullTotalPhys), m.dwMemoryLoad))
        load = _cpu_load()
        if load is not None:
            lines.append("CPU 占用 %.0f%%" % load)
        if p:
            if p.BatteryLifePercent == 255:
                lines.append("电池：没有电池（台式机或读数不可用）")
            else:
                lines.append("电池 %d%%%s" % (p.BatteryLifePercent,
                                             "（在充电）" if p.ACLineStatus == 1 else "（用电池）"))
        lines.append("开机 %s" % _uptime())
        lines += _disks()
        return {"ok": True, "summary": "\n".join(lines)}

    def sys_procs(a):
        try:
            n = max(3, min(25, int(a.get("limit") or 8)))
        except Exception:
            n = 8
        rows = _procs(n)
        if not rows:
            return {"ok": False, "summary": "读不到进程列表"}
        return {"ok": True, "summary": "吃内存最多的 %d 个：\n%s" % (len(rows), "\n".join(rows))}

    ctx.register_tool("sys_info", "看这台电脑现在的电量、内存、CPU、磁盘和开机时长", {
        "type": "object", "properties": {}, "required": []}, sys_info)
    ctx.register_tool("sys_procs", "列出最占内存的进程", {
        "type": "object", "properties": {
            "limit": {"type": "integer", "description": "列几个，默认 8"}},
        "required": []}, sys_procs)
