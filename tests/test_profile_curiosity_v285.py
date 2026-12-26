# -*- coding: utf-8 -*-
"""v285：画像为空时允许自然了解用户，但不做机械追问。"""
from __future__ import annotations

from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


def test_empty_profile_hint_is_optional_not_scheduled():
    app = (BASE / 'app.js').read_text(encoding='utf-8')
    assert '[画像空缺]' in app
    assert '当前话题合适时可以自然问一个具体的小问题' in app
    assert '不要连续追问，不要每次都问' in app
    assert '也不要为了填画像硬问' in app
    # 只改上下文提示，不新增定时追问任务
    assert 'profileAsk' not in app
    assert '画像追问' not in app


def test_empty_profile_card_explains_occasional_questions():
    app = (BASE / 'app.js').read_text(encoding='utf-8')
    assert '遇到合适的话题，我偶尔会问一个具体的小问题，但不会每次都问' in app
