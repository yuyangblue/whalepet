# -*- coding: utf-8 -*-
"""Windows DPAPI 加解密（无 pywebview 依赖），供 sidecar 读取 chatkey.bin。

与旧版 main.py 的 _dpapi_protect/_dpapi_unprotect 等价：用当前 Windows 用户密钥
加解密，换用户/换机器解不开。非 Windows 平台直接报错（本项目仅 Windows 发布）。
"""
from __future__ import annotations

_available = hasattr(__import__("ctypes"), "windll")

if _available:  # pragma: no cover - Windows 专用分支
    import ctypes
    import ctypes.wintypes

    class _DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", ctypes.wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_byte))]

    def _blob(data: bytes):
        buf = ctypes.create_string_buffer(data, len(data))
        return _DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte))), buf

    def protect(data: bytes) -> bytes:
        in_blob, _keep = _blob(data)
        out = _DATA_BLOB()
        ok = ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out))
        if not ok:
            raise OSError("CryptProtectData failed: %s" % ctypes.GetLastError())
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(out.pbData)

    def unprotect(data: bytes) -> bytes:
        in_blob, _keep = _blob(data)
        out = _DATA_BLOB()
        ok = ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out))
        if not ok:
            raise OSError("CryptUnprotectData failed: %s" % ctypes.GetLastError())
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(out.pbData)

else:  # pragma: no cover
    def protect(data: bytes) -> bytes:
        raise OSError("DPAPI 仅支持 Windows")

    def unprotect(data: bytes) -> bytes:
        raise OSError("DPAPI 仅支持 Windows")


def available() -> bool:
    return _available
