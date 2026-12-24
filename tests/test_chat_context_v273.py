# -*- coding: utf-8 -*-
"""v273：聊天上下文按对话消息计数，并从 chatOld 补回被工具卡片挤出窗口的近期聊天。"""
from __future__ import annotations

from pathlib import Path


BASE = Path(__file__).resolve().parents[1]


def _between(text: str, start: str, end: str) -> str:
    i = text.index(start)
    j = text.index(end, i)
    return text[i:j]


def test_ctx_tail_reads_chat_old_and_counts_only_talk_messages():
    app = (BASE / "app.js").read_text(encoding="utf-8")
    ctx = _between(app, "function ctxTail() {", "/* v231")
    assert "DB.chatOld" in ctx
    assert ".filter(m => m && (m.role === 'user' || m.role === 'pet'))" in ctx
    assert "CTX_TAIL_MAX_MSGS = 80" in app and "CTX_TAIL_MAX_CHARS = 12000" in app
    assert "after.slice(-60)" not in ctx and "slice(-12)" not in ctx
    # 状态栏显示实际发送的上下文条数（而不是只看 DB.chat 的 60 条窗口）
    st = _between(app, "function stRefresh() {", "function maybeCompress")
    assert "ctxTail().length" in st
    assert "getChat().filter(x => x.role === 'user' || x.role === 'pet').length" not in st
