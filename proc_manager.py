# -*- coding: utf-8 -*-
"""v210：桌宠自己拉起的命令 / 长任务进程中心。

只托管「桌宠通过 shell_run / proc_start 启动」的进程：

- 短命令同步等结果；超过等待时间还没结束的，不杀，自动转成后台任务；
- 后台任务保留 PID、工作目录、起止时间、退出码、内存 / CPU 采样和最近输出，
  输出同时落盘到日志文件，方便事后翻；
- stop() 用 taskkill /T 连子进程树一起停，避免 dev server 这类派生进程变孤儿。

不依赖 psutil：内存和 CPU 时间直接走 Win32 API；非 Windows 退化为只给 PID/时长。
进程记录只在内存里（日志文件持久），桌宠重启后不能再 stop 上一代进程，
这是有意的边界：不碰不是自己这一代拉起的 PID。
"""
from __future__ import annotations

import base64
import collections
import ctypes
import datetime as _dt
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

try:  # Windows 类型
    from ctypes import wintypes
except Exception:  # pragma: no cover - 非 Windows
    wintypes = None


MAX_TASKS = 30                 # 内存里最多留多少条任务记录
TAIL_LINES = 400               # 每个任务环形缓冲保留的行数
LINE_CAP = 2000                # 单行最长字符，防止进度条刷爆内存
OUTPUT_CAP = 12000             # 同步返回给模型的输出上限
LOG_KEEP_DAYS = 7             # 日志文件保留天数


def _now_hms():
    return _dt.datetime.now().strftime('%H:%M:%S')


def _find_shell():
    """优先 pwsh 7，退回系统自带 Windows PowerShell。"""
    exe = shutil.which('pwsh') or shutil.which('powershell')
    if exe:
        return exe
    cand = r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe'
    return cand if Path(cand).exists() else 'powershell'


def _encode_ps(command: str) -> str:
    """把命令包成 UTF-8 输出并编码为 -EncodedCommand，绕开引号转义地狱。"""
    script = (
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
        "$OutputEncoding=[System.Text.Encoding]::UTF8; "
        # 重定向 stderr=STDOUT 时，递归扫描等 cmdlet 的进度记录会被序列化成 CLIXML 混进输出，
        # 关掉进度流从源头消除（v219 真机日志满屏 <Objs> 的根因）。
        "$ProgressPreference='SilentlyContinue'; "
        "$env:PYTHONIOENCODING='utf-8'; "
        + command
    )
    return base64.b64encode(script.encode('utf-16-le')).decode('ascii')


class _MemCounters(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


class ProcManager:
    def __init__(self, log_dir=None, shell=None):
        self.log_dir = Path(log_dir) if log_dir else None
        if self.log_dir is not None:
            try:
                self.log_dir.mkdir(parents=True, exist_ok=True)
                self._clean_old_logs()
            except Exception:
                self.log_dir = None
        self.shell = shell or _find_shell()
        self._lock = threading.RLock()
        self._tasks = collections.OrderedDict()
        self._seq = 0
        self._kernel32 = None
        self._psapi = None
        if os.name == 'nt' and wintypes is not None:
            try:
                self._kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
                self._psapi = ctypes.WinDLL('psapi', use_last_error=True)
            except Exception:
                self._kernel32 = None
                self._psapi = None

    # ---------- 日志清理 ----------
    def _clean_old_logs(self):
        if self.log_dir is None:
            return
        cutoff = time.time() - LOG_KEEP_DAYS * 86400
        try:
            for f in self.log_dir.glob('*.log'):
                try:
                    if f.stat().st_mtime < cutoff:
                        f.unlink()
                except Exception:
                    pass
        except Exception:
            pass

    def _log_path(self, tid: str) -> Path | None:
        if self.log_dir is None:
            return None
        return self.log_dir / ('%s.log' % tid)

    # ---------- 启动 ----------
    def _spawn(self, command: str, cwd: str | None):
        command = str(command or '').strip()
        if not command:
            raise ValueError('命令是空的')
        if len(command) > 8000:
            raise ValueError('命令太长（>8000 字符），拆成几步跑')
        workdir = str(cwd or '').strip() or None
        if workdir and not Path(workdir).is_dir():
            raise ValueError('工作目录不存在：%s' % workdir)

        self._seq += 1
        tid = 'p%04d-%d' % (self._seq, int(time.time()) % 100000)
        enc = _encode_ps(command)
        args = [self.shell, '-NoProfile', '-ExecutionPolicy', 'Bypass',
                '-EncodedCommand', enc]
        creationflags = 0
        if os.name == 'nt':
            # 独立进程组：taskkill /T 能整棵树停，也避免 Ctrl 信号串到桌宠。
            creationflags = getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0x00000200)
        env = dict(os.environ)
        env['PYTHONIOENCODING'] = 'utf-8'
        proc = subprocess.Popen(
            args, cwd=workdir or None, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            text=True, encoding='utf-8', errors='replace',
            creationflags=creationflags, env=env, bufsize=1,
        )
        log_path = self._log_path(tid)
        rec = {
            'id': tid,
            'command': command,
            'cwd': workdir or str(Path.cwd()),
            'pid': proc.pid,
            'started': time.time(),
            'started_hms': _now_hms(),
            'ended': None,
            'exit_code': None,
            'status': 'running',      # running / exited / stopped
            'background': False,
            'lines': collections.deque(maxlen=TAIL_LINES),
            'log_file': str(log_path) if log_path else '',
            'mem_mb': None,
            'cpu_percent': None,
            '_cpu_base': None,
            '_wall_base': None,
            '_proc': proc,
            '_fh': None,
        }
        if log_path is not None:
            try:
                rec['_fh'] = open(log_path, 'a', encoding='utf-8', errors='replace')
                rec['_fh'].write('\n===== %s  cwd=%s =====\n' % (_now_hms(), rec['cwd']))
                rec['_fh'].write('$ ' + command + '\n')
                rec['_fh'].flush()
            except Exception:
                rec['_fh'] = None

        def _pump():
            fh = rec.get('_fh')
            try:
                for raw in proc.stdout:
                    line = raw.rstrip('\r\n')
                    if len(line) > LINE_CAP:
                        line = line[:LINE_CAP] + ' …[截断]'
                    with self._lock:
                        rec['lines'].append(line)
                    if fh is not None:
                        try:
                            fh.write(line + '\n')
                            fh.flush()
                        except Exception:
                            pass
            except Exception:
                pass
            finally:
                try:
                    proc.wait()
                except Exception:
                    pass
                if fh is not None:
                    try:
                        fh.write('===== 结束 code=%s =====\n' % proc.returncode)
                        fh.close()
                    except Exception:
                        pass
                with self._lock:
                    rec['ended'] = time.time()
                    rec['exit_code'] = proc.returncode
                    if rec['status'] == 'running':
                        # stop() 会先把 status 置成 stopped；这里只记录自然退出。
                        rec['status'] = 'exited'

        t = threading.Thread(target=_pump, name='proc-pump-%s' % tid, daemon=True)
        t.start()
        rec['_pump'] = t
        with self._lock:
            self._tasks[tid] = rec
            self._evict_locked()
        return rec

    def _evict_locked(self):
        while len(self._tasks) > MAX_TASKS:
            oldest = None
            for tid, r in self._tasks.items():
                if r.get('status') != 'running':
                    oldest = tid
                    break
            if oldest is None:
                break
            self._tasks.pop(oldest, None)

    # ---------- 同步 / 后台 ----------
    def run_sync(self, command: str, cwd: str | None = None, timeout: float = 20.0):
        """跑一条命令并等它结束；超时不杀，转后台任务返回 task_id。"""
        try:
            timeout = max(1.0, min(120.0, float(timeout or 20)))
        except Exception:
            timeout = 20.0
        try:
            rec = self._spawn(command, cwd)
        except ValueError as e:
            return {'ok': False, 'summary': str(e)}
        proc = rec['_proc']
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            with self._lock:
                rec['background'] = True
                tail = self._tail_text(rec, 60)
            return {
                'ok': True, 'background': True, 'task_id': rec['id'], 'pid': rec['pid'],
                'summary': ('命令跑了 %.0f 秒还没结束，已转到后台任务 %s（PID %s）。'
                            '用 proc_log 看输出、proc_stop 停止。'
                            % (timeout, rec['id'], rec['pid'])),
                'tail': tail[-4000:],
            }
        # 给读线程一点时间把最后几行收进 deque。
        pump = rec.get('_pump')
        if pump is not None:
            pump.join(1.5)
        with self._lock:
            code = rec['exit_code']
            out = self._tail_text(rec, 200)
        ok = (code == 0)
        summary = ('退出码 %s；' % code) + self._brief(out)
        return {
            'ok': ok, 'background': False, 'task_id': rec['id'], 'pid': rec['pid'],
            'exit_code': code,
            'summary': summary[:600],
            'output': out[-OUTPUT_CAP:],
            'log_file': rec.get('log_file', ''),
        }

    def start(self, command: str, cwd: str | None = None):
        """直接作为长期后台任务启动；短等 1.5s 捕获「命令不存在」这类秒退。"""
        try:
            rec = self._spawn(command, cwd)
        except ValueError as e:
            return {'ok': False, 'summary': str(e)}
        time.sleep(1.5)
        with self._lock:
            status = rec['status']
            code = rec['exit_code']
            tail = self._tail_text(rec, 40)
        if status != 'running':
            return {
                'ok': False, 'task_id': rec['id'], 'pid': rec['pid'], 'exit_code': code,
                'summary': '任务启动后很快退出（code=%s）：%s' % (code, self._brief(tail)),
                'output': tail[-4000:], 'log_file': rec.get('log_file', ''),
            }
        return {
            'ok': True, 'task_id': rec['id'], 'pid': rec['pid'],
            'summary': '已在后台启动 %s（PID %s，目录 %s）。用 proc_log 看输出、proc_stop 停止。'
                       % (rec['id'], rec['pid'], rec['cwd']),
            'log_file': rec.get('log_file', ''),
        }

    # ---------- 查询 ----------
    def _tail_text(self, rec, lines=80):
        rows = list(rec.get('lines') or [])
        if lines and len(rows) > lines:
            rows = rows[-lines:]
        text = '\n'.join(rows)
        try:
            # 兜底清洗旧进程/原生命令仍可能吐出的 CLIXML 序列化噪声（只影响返回给模型的文本，
            # 原始行已逐行写入日志文件，不影响排查）。
            from tool_catalog import clean_ps_output
            return clean_ps_output(text)
        except Exception:
            return text

    def _sample_resources(self, rec):
        """按需采样内存与 CPU%；失败就保留 None，不影响任务列表。"""
        if os.name != 'nt' or self._kernel32 is None or self._psapi is None:
            return
        pid = rec.get('pid')
        if not pid or rec.get('status') != 'running':
            return
        try:
            PROCESS_QUERY_INFORMATION = 0x0400
            PROCESS_VM_READ = 0x0010
            h = self._kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, int(pid))
            if not h:
                return
            try:
                counters = _MemCounters()
                counters.cb = ctypes.sizeof(_MemCounters)
                if self._psapi.GetProcessMemoryInfo(h, ctypes.byref(counters), counters.cb):
                    rec['mem_mb'] = round(counters.WorkingSetSize / 1048576.0, 1)
                class _FT(ctypes.Structure):
                    _fields_ = [("dwLowDateTime", wintypes.DWORD),
                                ("dwHighDateTime", wintypes.DWORD)]
                ct, et, kt, ut = _FT(), _FT(), _FT(), _FT()
                if self._kernel32.GetProcessTimes(h, ctypes.byref(ct), ctypes.byref(et),
                                                  ctypes.byref(kt), ctypes.byref(ut)):
                    def _u(ft):
                        return (ft.dwHighDateTime << 32) | ft.dwLowDateTime
                    busy = (_u(kt) + _u(ut)) / 1e7  # 100ns -> 秒
                    now = time.time()
                    if rec.get('_cpu_base') is not None:
                        db = busy - rec['_cpu_base']
                        dw = now - rec['_wall_base']
                        if dw > 0.05:
                            cores = max(1, os.cpu_count() or 1)
                            pct = db / dw / cores * 100.0
                            rec['cpu_percent'] = round(max(0.0, min(100.0 * cores, pct)), 1)
                    rec['_cpu_base'] = busy
                    rec['_wall_base'] = now
            finally:
                self._kernel32.CloseHandle(h)
        except Exception:
            return

    def _public(self, rec, with_output=False, lines=80):
        with self._lock:
            self._sample_resources(rec)
            elapsed = (rec.get('ended') or time.time()) - rec['started']
            out = {
                'id': rec['id'],
                'pid': rec['pid'],
                'command': rec['command'][:300],
                'cwd': rec['cwd'],
                'status': rec['status'],
                'background': bool(rec.get('background')),
                'started': rec.get('started_hms') or '',
                'elapsed_sec': int(max(0, elapsed)),
                'exit_code': rec.get('exit_code'),
                'mem_mb': rec.get('mem_mb'),
                'cpu_percent': rec.get('cpu_percent'),
                'log_file': rec.get('log_file', ''),
            }
            if with_output:
                out['output'] = self._tail_text(rec, lines)[-OUTPUT_CAP:]
        return out

    def list_tasks(self, include_done=True):
        with self._lock:
            recs = list(self._tasks.values())
        running = [r for r in recs if r['status'] == 'running']
        done = [r for r in recs if r['status'] != 'running']
        running.sort(key=lambda r: r['started'], reverse=True)
        done.sort(key=lambda r: r.get('ended') or r['started'], reverse=True)
        ordered = running + (done if include_done else [])
        items = [self._public(r) for r in ordered[:MAX_TASKS]]
        return {
            'ok': True,
            'summary': ('%d 个在跑，最近共 %d 条' % (len(running), len(items)))
                       if items else '没有由我启动的命令任务',
            'running': len(running),
            'items': items,
        }

    def logs(self, task_id: str, lines: int = 80):
        tid = str(task_id or '').strip()
        try:
            lines = max(10, min(400, int(lines or 80)))
        except Exception:
            lines = 80
        with self._lock:
            rec = self._tasks.get(tid)
            if rec is None:
                return {'ok': False, 'summary': '没有这个任务：%s（只保留最近 %d 条）' % (tid, MAX_TASKS)}
            return {'ok': True, **self._public(rec, with_output=True, lines=lines)}

    def stop(self, task_id: str):
        tid = str(task_id or '').strip()
        with self._lock:
            rec = self._tasks.get(tid)
            if rec is None:
                return {'ok': False, 'summary': '没有这个任务：%s' % tid}
            if rec['status'] != 'running':
                return {'ok': True, 'summary': '%s 已经结束（%s）' % (tid, rec['status'])}
            pid = rec['pid']
        try:
            if os.name == 'nt':
                r = subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'],
                                   capture_output=True, text=True, timeout=12)
                if r.returncode != 0:
                    # 进程可能刚好自然退出；确认一下。
                    with self._lock:
                        alive = rec['status'] == 'running'
                    if alive:
                        return {'ok': False, 'summary': '停止失败：%s' % (r.stderr or r.stdout or '')[:160]}
            else:  # pragma: no cover
                try:
                    os.killpg(os.getpgid(pid), 15)
                except Exception:
                    pass
            with self._lock:
                rec['status'] = 'stopped'
                rec['ended'] = time.time()
            return {'ok': True, 'summary': '已停止任务 %s（PID %s）及其子进程' % (tid, pid)}
        except Exception as e:
            return {'ok': False, 'summary': '停止出错：%s' % str(e)[:160]}

    @staticmethod
    def _brief(text: str) -> str:
        text = (text or '').strip()
        if not text:
            return '没有输出'
        last = text.splitlines()[-1] if text.splitlines() else text
        return last[:160]
