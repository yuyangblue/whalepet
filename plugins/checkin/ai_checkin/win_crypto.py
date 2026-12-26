# -*- coding: utf-8 -*-
"""Windows 下与 Chromium / Electron 相关的解密小工具（只做本机读取，不写任何文件）。"""
from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes as w
import json
import os

from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", w.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def dpapi_unprotect(data: bytes) -> bytes:
    """调用 Windows DPAPI（当前用户）解密一段数据。"""
    buf = ctypes.create_string_buffer(data, len(data))
    blobin = _DATA_BLOB(len(data), buf)
    blobout = _DATA_BLOB()
    ok = ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(blobin), None, None, None, None, 0, ctypes.byref(blobout)
    )
    if not ok:
        raise OSError("DPAPI 解密失败（可能不是当前用户创建的凭证）")
    try:
        return ctypes.string_at(blobout.pbData, blobout.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blobout.pbData)


def load_os_crypt_key(user_data_dir: str) -> bytes:
    """读取 Chromium/Electron 系应用的 Local State，解出 os_crypt 主密钥（32 字节）。"""
    path = os.path.join(user_data_dir, "Local State")
    with open(path, "r", encoding="utf-8") as f:
        state = json.load(f)
    enc = state.get("os_crypt", {}).get("encrypted_key")
    if not enc:
        raise ValueError("Local State 中没有 os_crypt.encrypted_key")
    raw = base64.b64decode(enc)
    if raw[:5] != b"DPAPI":
        raise ValueError("os_crypt 密钥不是 DPAPI 保护格式")
    return dpapi_unprotect(raw[5:])


def oscrypt_decrypt(blob: bytes, key: bytes) -> bytes:
    """解开 Chromium v10 加密块：v10 + 12 字节 nonce + 密文 + 16 字节 tag（AES-256-GCM）。

    若某些版本使用旧式 AES-256-CBC（IV 为 16 个空格）也能兜底解出。
    """
    if blob[:3] != b"v10":
        raise ValueError("不支持的加密块前缀：%r" % blob[:3])
    body = blob[3:]
    # 1) 新版：AES-GCM
    try:
        nonce, ct, tag = body[:12], body[12:-16], body[-16:]
        cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
        return cipher.decrypt_and_verify(ct, tag)
    except Exception:
        pass
    # 2) 旧版：AES-CBC，IV = 16 个空格
    try:
        return unpad(AES.new(key, AES.MODE_CBC, b" " * 16).decrypt(body), 16)
    except Exception as exc:  # pragma: no cover
        raise ValueError("无法解密该 v10 数据块") from exc
