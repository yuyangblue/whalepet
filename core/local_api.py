# -*- coding: utf-8 -*-
"""本机 HTTP 接口共用的小工具：token 校验与 JSON 响应。"""
from __future__ import annotations

import hmac
import json


def extract_token(headers, query):
    """从请求头或查询串取出本机 token（去 Bearer 前缀）。"""
    for key, value in (headers or {}).items():
        if str(key).lower() in ("x-study-token", "authorization"):
            got = str(value or "").strip()
            if got.lower().startswith("bearer "):
                got = got[7:].strip()
            return got
    return str((query or {}).get("token") or "").strip()


def token_ok(headers, query, expected):
    got = extract_token(headers, query)
    return bool(got and expected and hmac.compare_digest(got, str(expected)))


def json_response(status, obj):
    data = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
    return status, "application/json; charset=utf-8", data
