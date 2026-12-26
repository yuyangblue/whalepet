# -*- coding: utf-8 -*-
"""v282 实现清单 #9/#13：记忆整理透明化与画像参考资料。"""
from __future__ import annotations

from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


def test_mind_tidy_ui_and_api_are_wired():
    app = (BASE / 'app.js').read_text(encoding='utf-8')
    html = (BASE / 'index.html').read_text(encoding='utf-8')
    for fn in (
        'function mindTidyRule()',
        'function mindTidyFreq()',
        'function mindTidySetFreq(mode)',
        'function mindTidyUndo()',
        'function renderMindTidy()',
        'window.__mindTidyChanges',
        'window.__mindTidyUndo',
        'window.__mindTidyFreq',
    ):
        assert fn in app, fn
    for element in ('mindTidyNow', 'mindTidyFreq', 'mindTidyUndo', 'mindTidyChanges', 'mindTidyStat'):
        assert ('id="%s"' % element) in html, element
    assert 'white-space:pre-wrap' in html
    assert 'app.js?b=340' in html


def test_mind_tidy_apply_tracks_changes_and_undo_snapshot():
    app = (BASE / 'app.js').read_text(encoding='utf-8')
    assert 'changes: changes.slice(0, 30), undo: changedTotal ? undo : null' in app
    assert '合并记忆：' in app and '新增记忆：' in app and '更新记忆：' in app
    assert '删除记忆：' in app and '更新画像：' in app and '调整性格：' in app
    assert 'st.undone = true;' in app
    assert 'if (!changes.length) changes.push(' in app
    assert 'if (cnt) cnt.textContent = memLines(DB.memFile).length' in app
    assert 'renderMindTidy();' in app


def test_mind_tidy_material_includes_goals_and_week_report():
    app = (BASE / 'app.js').read_text(encoding='utf-8')
    assert '整理画像和性格时要综合下面所有材料，不要只看聊天' in app
    assert 'function mindWeekDigest(week)' in app
    assert '在追目标：' in app
    assert '本周学习总结：' in app
    assert 'a.study_weekly(ymd(weekStart()))' in app
    assert 'snap.weekReport = week' in app
