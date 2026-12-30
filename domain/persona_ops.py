# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域 人格与好感（由 DomainService 组合；对外入口仍是 apply(op)）。"""
from __future__ import annotations

from domain.domain_common import *
from domain.domain_common import today_key as _common_today_key


def today_key():
    """兼容旧测试 monkeypatch domain_service.today_key：运行时优先走 domain_service 模块属性。"""
    import sys
    ds = sys.modules.get('domain.domain_service')
    return getattr(ds, 'today_key', _common_today_key)() if ds is not None else _common_today_key()


class PersonaOpsMixin:
    def _persona(self):
        """读性格域；还没迁过就读老档 data.json 里那份，读不出就用默认。

        v205：关系值台账 DB.aff 下沉到 persona 域的 aff 字段；域里还没有时，
        一次性从老 data.json 顶层 aff（或旧标量 persona.affinity）导入。
        """
        data = {}
        try:
            data = self._data_obj() or {}
        except Exception:
            data = {}
        value = None
        domain_raw = None
        try:
            domain_raw = self.store.read_domain('persona', None)
            value = domain_raw
        except Exception:
            value = None
        if not isinstance(value, dict) or not value:
            value = data.get('persona')
        p = persona_norm(value)
        domain_has_aff = isinstance(domain_raw, dict) and isinstance(domain_raw.get('aff'), dict)
        if not domain_has_aff:
            legacy_aff = data.get('aff')
            if isinstance(legacy_aff, dict) or isinstance(legacy_aff, (int, float)):
                p['aff'] = aff_norm(legacy_aff)
                p['affinity'] = p['aff']['v']
        return p

    def _op_aff_sync(self, op):
        """前端关系值台账的事务化镜像写入（每日上限/衰减仍由前端游戏规则计算，
        这里负责校验、版本化落 persona 域并推同步）。"""
        cur = self._persona()
        aff = aff_norm(op.get('aff'))
        cur['aff'] = aff
        cur['affinity'] = aff['v']
        saved = self.store.replace_domain('persona', cur, source='learn_apply',
                                          action='aff_sync',
                                          note=str(op.get('op_id') or '')[:40], bump=True)
        if not saved.get('ok'):
            return {'ok': False, 'err': str(saved.get('err') or '关系值没写进去')[:120]}
        rev = int(saved.get('version') or 0)
        return {'ok': True, 'summary': '关系值已同步', 'data': dict(aff),
                'sync': {'domain': 'persona', 'items': dict(cur), 'rev': rev,
                         'kind': 'aff_sync'}}

    def _op_persona_set(self, op):
        cur = self._persona()
        cfg, changed = persona_apply(cur, op)
        saved = self.store.replace_domain('persona', cfg, source='learn_apply',
                                          action='persona_set',
                                          note=str(op.get('op_id') or '')[:40], bump=True)
        if not saved.get('ok'):
            return {'ok': False, 'err': str(saved.get('err') or '性格没写进去')[:120]}
        rev = int(saved.get('version') or 0)
        summary = ('改了：' + '、'.join(changed)) if changed else '性格没变，和你现在一样'
        return {'ok': True, 'summary': summary, 'data': dict(cfg),
                'sync': {'domain': 'persona', 'items': dict(cfg), 'rev': rev,
                         'kind': 'persona_set'}}

    def _op_persona_undo(self, op):
        cur = self._persona()
        cfg, ok, label = persona_undo(cur)
        if not ok:
            return {'ok': False, 'summary': label}
        saved = self.store.replace_domain('persona', cfg, source='learn_apply',
                                          action='persona_undo',
                                          note=str(op.get('op_id') or '')[:40], bump=True)
        if not saved.get('ok'):
            return {'ok': False, 'err': str(saved.get('err') or '撤回没写进去')[:120]}
        rev = int(saved.get('version') or 0)
        return {'ok': True, 'summary': label, 'data': dict(cfg),
                'sync': {'domain': 'persona', 'items': dict(cfg), 'rev': rev,
                         'kind': 'persona_undo'}}
