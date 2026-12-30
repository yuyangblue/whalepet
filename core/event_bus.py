# -*- coding: utf-8 -*-
"""sidecar 事件总线（M4）。

旧应用用 `pet_eval` 往页面 `evaluate_js(window.__bridgeIn(...))` 推送；sidecar 无窗口，
改为把推送 payload 入队，前端通过 `/api/agent/events/poll` 轮询取走并渲染
（notice 通知 / mail 邮件 / sticker / domain_sync 等）。线程安全，容量有限。
"""
from __future__ import annotations

import json
import re
import threading
from collections import deque

_BRIDGE_RE = re.compile(r"__bridgeIn\s*&&\s*window\.__bridgeIn\(\s*(\{.*\})\s*\)", re.S)


class EventBus:
    def __init__(self, maxlen=200):
        self._q = deque(maxlen=maxlen)
        self._lock = threading.Lock()

    def emit(self, payload):
        if not isinstance(payload, dict):
            return
        with self._lock:
            self._q.append(payload)

    def poll(self):
        with self._lock:
            items = list(self._q)
            self._q.clear()
        return items


def parse_bridge_js(js):
    """从 `window.__bridgeIn && window.__bridgeIn({...})` 中提取 payload。"""
    if not isinstance(js, str):
        return None
    match = _BRIDGE_RE.search(js)
    if not match:
        return None
    try:
        payload = json.loads(match.group(1))
        return payload if isinstance(payload, dict) else None
    except Exception:  # noqa: BLE001
        return None
