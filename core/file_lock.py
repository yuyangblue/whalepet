# -*- coding: utf-8 -*-
"""跨进程文件锁：给 data.json / plugins.json 的读-改-写串行化。

用于防止本 sidecar 的多请求/多实例并发写同一 JSON 时出现撕裂（半写状态）。
注意：旧版应用（鲸鱼娘）不遵守此锁，所以本锁只保证 sidecar 侧写入的原子与串行；
两程序间“整份覆盖”类的冲突需要靠单一写者（切流后旧应用不运行）来根治。
"""
from __future__ import annotations

import os
import time

try:
    import msvcrt  # Windows
except ImportError:  # pragma: no cover
    msvcrt = None
try:
    import fcntl  # POSIX
except ImportError:  # pragma: no cover
    fcntl = None


class InterProcessLock:
    def __init__(self, path, timeout=5.0):
        self.path = str(path)
        self.timeout = timeout
        self._fh = None

    def __enter__(self):
        # Windows 下 open(...,"a+") 的共享模式会与另一进程的句柄冲突，直接抛
        # PermissionError；os.open 使用 FILE_SHARE_READ|WRITE|DELETE，允许多个进程
        # 同时打开同一锁文件，再用 msvcrt.locking 争抢字节 0 的独占锁。
        deadline = time.time() + self.timeout
        while True:
            fh = None
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o666)
                fh = os.fdopen(fd, "r+b", buffering=0)
                if os.fstat(fd).st_size == 0:
                    fh.write(b" ")
                if msvcrt is not None:
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                elif fcntl is not None:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                self._fh = fh
                return self
            except OSError:
                if fh is not None:
                    try:
                        fh.close()
                    except OSError:
                        pass
                if time.time() >= deadline:
                    raise TimeoutError("等待文件锁超时：" + self.path)
                time.sleep(0.05)

    def __exit__(self, *exc):
        if self._fh is not None:
            try:
                if msvcrt is not None:
                    self._fh.seek(0)
                    msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
                elif fcntl is not None:
                    fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
            finally:
                self._fh.close()
                self._fh = None
        return False
