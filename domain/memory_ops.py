# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域 记忆（由 DomainService 组合；对外入口仍是 apply(op)）。"""
from __future__ import annotations

from domain.domain_common import *
from domain.domain_common import today_key as _common_today_key


def today_key():
    """兼容旧测试 monkeypatch domain_service.today_key：运行时优先走 domain_service 模块属性。"""
    import sys
    ds = sys.modules.get('domain.domain_service')
    return getattr(ds, 'today_key', _common_today_key)() if ds is not None else _common_today_key()


class MemoryOpsMixin:
    def _mem_file(self):
        try:
            v = self.store.read_domain('memory_file', '')
        except Exception:
            return ''
        return v if isinstance(v, str) else ''

    def _save_memory(self, items, mem_file, action, op_id):
        mem_file = mem_norm_text(mem_file)
        if callable(self._mem_writer):
            try:
                self._mem_writer(mem_file)
            except Exception:
                pass
        s1 = self.store.replace_domain('memory', items, source='learn_apply',
                                       action=action, note=str(op_id or '')[:40], bump=True)
        s2 = self.store.replace_domain('memory_file', mem_file, source='learn_apply',
                                       action=action, note=str(op_id or '')[:40], bump=True)
        return [{'domain': 'memory', 'items': items, 'rev': int(s1.get('version') or 0),
                 'touched': [], 'kind': action},
                {'domain': 'memory_file', 'items': mem_file, 'rev': int(s2.get('version') or 0),
                 'touched': [], 'kind': action}]

    def _op_memory_add(self, op):
        text = str(op.get('text') or '').strip()
        if not text:
            return {'ok': False, 'err': '要记什么？内容空着'}
        items = self._list('memory')
        it = mem_add_item(items, text, str(op.get('source') or 'chat'))
        if it is None:
            return {'ok': False, 'err': '没写进去'}
        mem_file = self._mem_file()
        line = mem_key(it.get('text'))
        if line not in mem_lines(mem_file):
            mem_file = re.sub(r'\s+$', '', mem_norm_text(mem_file)) + '\n- ' + line + '\n'
        sync = self._save_memory(items, mem_file, 'memory_add', op.get('op_id'))
        return {'ok': True, 'id': it.get('id'), 'summary': '记进记事本了：' + text[:30],
                'data': {'id': it.get('id'), 'path': 'memory.md'}, 'sync': sync}

    def _op_memory_delete(self, op):
        items = self._list('memory')
        hit = mem_find_item(items, op.get('keyword') or op.get('text') or '', op.get('id') or '')
        if hit['item'] is None:
            if hit['many'] > 1:
                return {'ok': False, 'err': '记忆里有 %d 条都能对上，换一个更准的关键词' % hit['many'],
                        'data': {'candidates': hit['cands']}}
            return {'ok': False, 'err': '记事本里没找到这一条'}
        item = hit['item']
        text = item.get('text') or ''
        item['deleted'] = True
        item['deletedAt'] = datetime.now().isoformat()
        mem_file = mem_norm_text(mem_strip_deleted(self._mem_file(), items))
        sync = self._save_memory(items, mem_file, 'memory_delete', op.get('op_id'))
        return {'ok': True, 'id': item.get('id'), 'summary': '从记事本删掉了：' + text[:30],
                'data': {'id': item.get('id')}, 'sync': sync}

    def _op_memory_update(self, op):
        items = self._list('memory')
        src = str(op.get('from') or '')
        hit = mem_find_item(items, src, '')
        if hit['item'] is None:
            if hit['many'] > 1:
                return {'ok': False, 'err': '记忆里有好几条都能对上，换一个更准的说法'}
            return {'ok': False, 'err': '记事本里没找到「%s」' % src}
        new_text0 = mem_key(op.get('to') or '')
        if not new_text0:
            return {'ok': False, 'err': '要改成什么？'}
        item = hit['item']
        old_text = item.get('text') or ''
        needle = r'\s*'.join(re.escape(ch) for ch in src)
        try:
            new_text = re.sub(needle, lambda m: new_text0, old_text, count=1, flags=re.I)
        except Exception:
            new_text = old_text
        if new_text == old_text:
            new_text = new_text0
        item['text'] = new_text
        lines = [new_text if mem_key(t) == mem_key(old_text) else t
                 for t in mem_lines(self._mem_file())]
        mem_file = mem_norm_text(mem_head() + '\n'.join('- ' + t for t in lines) + '\n')
        sync = self._save_memory(items, mem_file, 'memory_update', op.get('op_id'))
        return {'ok': True, 'id': item.get('id'), 'text': new_text,
                'summary': '已把「%s」改成「%s」' % (old_text[:16], new_text[:16]),
                'data': {'id': item.get('id'), 'text': new_text}, 'sync': sync}
