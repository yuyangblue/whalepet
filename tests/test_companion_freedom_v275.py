# -*- coding: utf-8 -*-
"""v275：桌宠主动说话更自由、更重陪伴的参数与迁移回归。"""
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


def test_proactive_companion_defaults_are_more_free():
    app = (BASE / "app.js").read_text(encoding="utf-8")
    pure = (BASE / "pure.js").read_text(encoding="utf-8")
    # 主动陪聊节奏：普通 12 次/天、主动 20 次/天、间隔 15 分钟；随口陪聊 20/10 分钟就够
    assert "const PRO_GAP = 15 * 60000;" in app
    assert "const PRO_DAY_CAP = 12;" in app
    assert "if (mode === 'active') return 20;" in app
    assert "return mode === 'active' ? 10 : 20;" in app
    # 旧的 30 分钟/22:30 默认规则会迁移到新的 15 分钟/22:45，但保留用户自定义
    assert "r.op === 'proactive' && Number(r.every) === 30" in app
    assert "r.every = 15;" in app and "r.window = ['08:00', '22:45'];" in app
    # 节奏状态机：保护期 5 分钟、正常 30 分钟/主动 15 分钟、不再永久暂停
    assert "PROTECT_MS: 5 * 60 * 1000" in pure
    assert "active: 15 * 60 * 1000, normal: 30 * 60 * 1000" in pure
    assert "MAX_UNANSWERED: 6" in pure
    assert "pausedUntilUserReply" in pure
    assert "return deny('paused-until-user-reply')" not in pure
    # 陪伴档位文案同步
    assert "更自由地找你说话" in app
