# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域 其它 Agent 操作（由 DomainService 组合；对外入口仍是 apply(op)）。"""
from __future__ import annotations

from domain.domain_common import *
from domain.domain_common import today_key as _common_today_key


def today_key():
    """兼容旧测试 monkeypatch domain_service.today_key：运行时优先走 domain_service 模块属性。"""
    import sys
    ds = sys.modules.get('domain.domain_service')
    return getattr(ds, 'today_key', _common_today_key)() if ds is not None else _common_today_key()


class MiscOpsMixin:
    def _op_inbox_ack(self, op):
        ids = [str(x) for x in op.get('ids')] if isinstance(op.get('ids'), list) else []
        if not ids:
            msg = '要给哪几条 id'
            return {'ok': False, 'err': msg, 'summary': msg}
        items = self._list('inbox')
        n = 0
        for m in items:
            if m.get('id') in ids and not m.get('acked'):
                m['acked'] = True
                n += 1
        items = [m for m in items if not m.get('acked')][-40:]
        rev = self._save_domain('inbox', items, 'inbox_ack', op.get('op_id'))
        summary = '收起 %d 条' % n
        return {'ok': True, 'summary': summary,
                'sync': {'domain': 'inbox', 'items': items, 'rev': rev, 'kind': 'inbox_ack'}}
