# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域 目标与倒数日（由 DomainService 组合；对外入口仍是 apply(op)）。"""
from __future__ import annotations

from domain.domain_common import *
from domain.domain_common import today_key as _common_today_key


def today_key():
    """兼容旧测试 monkeypatch domain_service.today_key：运行时优先走 domain_service 模块属性。"""
    import sys
    ds = sys.modules.get('domain.domain_service')
    return getattr(ds, 'today_key', _common_today_key)() if ds is not None else _common_today_key()


class GoalOpsMixin:
    def _op_due_add(self, op):
        name = str(op.get('name') or '').strip()
        date = str(op.get('date') or '').strip()
        if not name or parse_day(date) is None:
            msg = '名字和日期（YYYY-MM-DD）都得有，且日期必须真实存在'
            return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
        items = self._list('dues')
        d = {'id': new_id('d'), 'name': name[:40], 'date': date}
        items.append(d)
        rev = self._save_domain('dues', items, 'due_add', op.get('op_id'))
        summary = '倒数日加好了：%s · %s' % (name, date[5:])
        return {'ok': True, 'summary': summary, 'data': {'id': d['id']},
                'sync': {'domain': 'dues', 'items': items, 'rev': rev, 'kind': 'due_add'}}

    def _op_due_update(self, op):
        items = self._list('dues')
        r = self._tool_find(items, op.get('keyword'), 'name', op.get('id'))
        if r['hit'] is None:
            msg = ('有好几个都对得上：' + '、'.join(r['cands'])) if r['many'] else '没这个倒数日'
            return {'ok': False, 'code': 'E_CONFLICT' if r['many'] else 'E_NOTFOUND',
                    'err': msg, 'summary': msg}
        d = r['hit']
        changed = []
        name = str(op.get('name') or '').strip()
        if name and name != d.get('name'):
            d['name'] = name[:40]
            changed.append('名字')
        if op.get('date'):
            nd = str(op.get('date') or '').strip()
            if parse_day(nd) is None:
                msg = '日期格式不对（要真实存在的 YYYY-MM-DD）'
                return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
            if nd != d.get('date'):
                d['date'] = nd
                changed.append('日期')
        if not changed:
            msg = '要改名字还是改日期？'
            return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
        rev = self._save_domain('dues', items, 'due_update', op.get('op_id'))
        summary = '「%s」改了%s（%s）' % (d.get('name'), '、'.join(changed), str(d.get('date'))[5:])
        return {'ok': True, 'summary': summary,
                'sync': {'domain': 'dues', 'items': items, 'rev': rev, 'kind': 'due_update'}}

    def _op_due_delete(self, op):
        items = self._list('dues')
        r = self._tool_find(items, op.get('keyword'), 'name', op.get('id'))
        if r['hit'] is None:
            msg = ('有好几个都对得上：' + '、'.join(r['cands'])) if r['many'] else '没这个倒数日'
            return {'ok': False, 'code': 'E_CONFLICT' if r['many'] else 'E_NOTFOUND',
                    'err': msg, 'summary': msg}
        hit = r['hit']
        items = [d for d in items if d.get('id') != hit.get('id')]
        rev = self._save_domain('dues', items, 'due_delete', op.get('op_id'))
        summary = '删掉了倒数日「%s」' % hit.get('name')
        return {'ok': True, 'summary': summary,
                'sync': {'domain': 'dues', 'items': items, 'rev': rev, 'kind': 'due_delete'}}

    def _save_goals(self, items, action, op_id):
        rev = self._save_domain('goals', items, action, op_id)
        if callable(self._goal_writer):
            try:
                self._goal_writer(items)
            except Exception:
                pass
        return rev

    def _goal_pick(self, items, op):
        """按 id 精确找，或按 keyword/title/text 模糊找。"""
        gid = str(op.get('id') or '').strip()
        if gid:
            hit = next((g for g in items if str(g.get('id') or '') == gid), None)
            return {'hit': hit, 'many': 1 if hit else 0, 'cands': []}
        kw = op.get('keyword') if op.get('keyword') is not None else (
            op.get('title') if op.get('title') is not None else op.get('text'))
        return goal_find(items, kw)

    def _op_goal_add(self, op):
        title = str(op.get('title') or op.get('text') or op.get('name') or '').strip()
        if not title:
            msg = '这个目标叫什么？'
            return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
        items = self._list('goals')
        if any(g.get('title') == title and g.get('status') == 'active' for g in items):
            msg = '已经有这个目标了'
            return {'ok': False, 'code': 'E_CONFLICT', 'err': msg, 'summary': msg}
        g = goal_new(title, op.get('why'), op.get('steps'))
        items.append(g)
        rev = self._save_goals(items, 'goal_add', op.get('op_id'))
        summary = '记下了目标「%s」%s' % (
            g['title'], ('，拆成 %d 步' % len(g['steps'])) if g['steps'] else '')
        return {'ok': True, 'summary': summary, 'data': {'id': g['id']},
                'sync': {'domain': 'goals', 'items': items, 'rev': rev, 'kind': 'goal_add'}}

    def _op_goal_update(self, op):
        items = self._list('goals')
        r = self._goal_pick(items, op)
        if r['hit'] is None:
            msg = ('有几个目标都对得上：' + '、'.join(r['cands'])) if r['many'] else '没找到这个目标'
            return {'ok': False, 'code': 'E_CONFLICT' if r['many'] else 'E_NOTFOUND',
                    'err': msg, 'summary': msg}
        g = r['hit']
        notes = []
        if op.get('add_step'):
            st = str(op.get('add_step'))[:80].strip()
            steps = g.get('steps') if isinstance(g.get('steps'), list) else []
            if st and not any(s.get('text') == st for s in steps):
                steps = steps + [{'text': st, 'done': False}]
                g['steps'] = steps
                notes.append('加了「%s」' % st[:20])
        if op.get('done_step'):
            kw = str(op.get('done_step'))
            steps = g.get('steps') if isinstance(g.get('steps'), list) else []
            s = next((x for x in steps if not x.get('done') and kw in str(x.get('text') or '')), None)
            if s is None:
                msg = '没找到这一步：' + kw
                return {'ok': False, 'code': 'E_NOTFOUND', 'err': msg, 'summary': msg}
            s['done'] = True
            notes.append('「%s」划掉了' % str(s.get('text'))[:20])
            if steps and all(x.get('done') for x in steps):
                g['status'] = 'done'
                notes.append('整个目标完成')
        if op.get('status'):
            g['status'] = str(op.get('status'))
            st = g['status']
            notes.append('标成完成了' if st == 'done' else ('先搁一搁' if st == 'paused' else '继续推进'))
        if op.get('why') is not None:
            g['why'] = str(op.get('why'))[:200]
            notes.append('改了原因')
        if not notes:
            msg = '要改哪一项？'
            return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
        g['updatedAt'] = int(time.time() * 1000)
        rev = self._save_goals(items, 'goal_update', op.get('op_id'))
        summary = '「%s」%s' % (g.get('title'), ('，'.join(notes) or '更新了'))
        return {'ok': True, 'summary': summary, 'data': {'id': g.get('id'), 'status': g.get('status')},
                'sync': {'domain': 'goals', 'items': items, 'rev': rev, 'kind': 'goal_update'}}

    def _op_goal_done(self, op):
        items = self._list('goals')
        r = self._goal_pick(items, op)
        if r['hit'] is None:
            msg = ('有几个目标都对得上：' + '、'.join(r['cands'])) if r['many'] else '没找到这个目标'
            return {'ok': False, 'code': 'E_CONFLICT' if r['many'] else 'E_NOTFOUND',
                    'err': msg, 'summary': msg}
        g = r['hit']
        done = bool(op.get('done', True))
        g['status'] = 'done' if done else 'active'
        g['updatedAt'] = int(time.time() * 1000)
        rev = self._save_goals(items, 'goal_done', op.get('op_id'))
        summary = ('目标「%s」完成了' if done else '目标「%s」重新开始了') % g.get('title')
        return {'ok': True, 'summary': summary,
                'data': {'id': g.get('id'), 'status': g.get('status')},
                'sync': {'domain': 'goals', 'items': items, 'rev': rev, 'kind': 'goal_done'}}

    def _op_goal_delete(self, op):
        items = self._list('goals')
        r = self._goal_pick(items, op)
        if r['hit'] is None:
            msg = ('有几个目标都对得上：' + '、'.join(r['cands'])) if r['many'] else '没找到这个目标'
            return {'ok': False, 'code': 'E_CONFLICT' if r['many'] else 'E_NOTFOUND',
                    'err': msg, 'summary': msg}
        hit = r['hit']
        items = [g for g in items if g.get('id') != hit.get('id')]
        rev = self._save_goals(items, 'goal_delete', op.get('op_id'))
        summary = '删掉了目标「%s」' % hit.get('title')
        return {'ok': True, 'summary': summary, 'data': {'id': hit.get('id')},
                'sync': {'domain': 'goals', 'items': items, 'rev': rev, 'kind': 'goal_delete'}}
