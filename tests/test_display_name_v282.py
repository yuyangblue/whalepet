# -*- coding: utf-8 -*-
"""v282 实现清单 #10：展示名改“糯米”，内部身份保持不变。"""
from __future__ import annotations

from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


def test_visible_display_name_is_nuomi():
    main = (BASE / 'main.py').read_text(encoding='utf-8')
    index = (BASE / 'index.html').read_text(encoding='utf-8')
    study = (BASE / 'study.html').read_text(encoding='utf-8')
    app = (BASE / 'app.js').read_text(encoding='utf-8')
    study_platform = (BASE / 'study_platform.py').read_text(encoding='utf-8')
    assert "TITLE = '糯米'" in main
    assert '<title>糯米</title>' in index
    assert 'alt="糯米"' in index
    assert '<title>糯米 · 星海手账</title>' in study
    assert '<b>糯米</b>' in study
    assert '正在翻开糯米的手账' in (BASE / 'study.css').read_text(encoding='utf-8')
    assert "create_window('糯米 · 学习平台'" in study_platform
    assert '你是「糯米」' in app
    assert '糯米-学习周报-' in app
    assert '糯米的魔法契约书' in (BASE / 'study/views/ai.js').read_text(encoding='utf-8')
    assert '糯米诊断' in (BASE / 'diagnostics.py').read_text(encoding='utf-8')
    assert '糯米' in (BASE / 'export_all.py').read_text(encoding='utf-8')


def test_internal_identity_stays_stable():
    main = (BASE / 'main.py').read_text(encoding='utf-8')
    app = (BASE / 'app.js').read_text(encoding='utf-8')
    pure = (BASE / 'pure.js').read_text(encoding='utf-8')
    spec = (BASE / 'whalepet.spec').read_text(encoding='utf-8')
    build = (BASE / 'build_release.py').read_text(encoding='utf-8')
    assert "'鲸鱼娘.exe'" in main
    assert "FG_SELF = PURE.FG_SELF || '鲸鱼娘.exe'" in app
    assert "var FG_SELF = '鲸鱼娘.exe'" in pure
    assert 'name="鲸鱼娘"' in spec
    assert 'DIST / "鲸鱼娘"' in build
    assert "WhalePet" in main


def test_plugin_and_built_chat_assets_use_display_name():
    code_plugin = (BASE / 'plugins' / 'code' / 'plugin.json').read_text(encoding='utf-8')
    files_plugin = (BASE / 'plugins' / 'files' / 'plugin.py').read_text(encoding='utf-8')
    lightbox = (BASE / 'frontend' / 'src' / 'lightbox.ts').read_text(encoding='utf-8')
    chat_view = (BASE / 'webui' / 'chat-view.js').read_text(encoding='utf-8')
    assert '让糯米在本机' in code_plugin
    assert '糯米的回收站' in files_plugin
    assert '糯米图片_' in lightbox
    assert '糯米图片_' in chat_view
