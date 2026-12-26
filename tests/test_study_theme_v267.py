# -*- coding: utf-8 -*-
"""v267：鲸鱼娘 · 星海手账视觉主题资源与打包配置回归。"""
from pathlib import Path
import re

BASE = Path(__file__).resolve().parent.parent


def test_study_theme_assets():
    html = (BASE / 'study.html').read_text(encoding='utf-8')
    css = (BASE / 'theme.css').read_text(encoding='utf-8')
    study_css = (BASE / 'study.css').read_text(encoding='utf-8')
    js = '\n'.join((BASE / 'study.js').read_text(encoding='utf-8') for _ in [0]) + '\n' + '\n'.join(
        p.read_text(encoding='utf-8') for p in sorted((BASE / 'study').rglob('*.js')))
    spec = (BASE / 'whalepet.spec').read_text(encoding='utf-8')
    assert 'theme.css?v=1' in html and 'study.css?v=19' in html and 'study/main.js?v=21' in html
    assert 'theme.css' in spec and '(str(BASE / "study"), "study")' in spec
    # 色板 / 字体 / 暗色方案
    for token in ('#FBF6EC', '#FFFDF8', '#22335C', '#3B5EA8', '#A8D8F0', '#F2A0AE', '#F6D98B', '#A8E0D0'):
        assert token.lower() in css.lower(), token
    assert '[data-theme="dark"]' in css and 'WP LXGW Subset' in css
    # 统一 SVG 图标库：覆盖导航、鲸鱼、鱼、贝壳、铃铛、星、天气主题等
    ids = set(re.findall(r'<symbol id="i-([a-z0-9-]+)"', html))
    for need in ('whale', 'whale-sleep', 'book', 'calendar', 'todo', 'stamp', 'starfish',
                 'focus', 'course', 'magic', 'fish', 'shell', 'bell', 'star', 'sparkle',
                 'ribbon', 'crown', 'bottle', 'moon', 'sun', 'auto', 'check', 'close',
                 'play', 'pause', 'refresh', 'plus', 'trash', 'edit'):
        assert need in ids, need
    assert 'class="ico' in html and 'sr-sprite' in html
    # 不再用 Unicode 字符充当图标，所有模板通过 ICON / SVG 渲染
    assert not re.search(r'[▦◫☑◉✎◷▤✦‹›✓×＋◐☀]', html + js)
    assert "export const ICON =" in js or "const ICON =" in js
    assert 'emptyHtml' in js
    # 页面主题类与各页专属视觉、暗色、响应式、减少动效
    for cls in ('page-review', 'page-calendar', 'page-todo', 'page-checkin',
                'page-mistake', 'page-focus', 'page-plan', 'page-ai'):
        assert '.%s' % cls in study_css
    for must in ('prefers-reduced-motion', '@media (max-width:', '.stat', '.modal-body',
                 '.spread-book', '.ck-ring', '.fx-bubble', '.wk-whale', '.contract-seal',
                 '.empty-art', '.todo-item.done .body::after'):
        assert must in study_css, must
    assert "viewEl.className = 'view page page-' + VIEW" in js
    assert 'modal-body' in js
