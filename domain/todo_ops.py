# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域 待办与子项（由 DomainService 组合；对外入口仍是 apply(op)）。"""
from __future__ import annotations

from domain.domain_common import *
from domain.domain_common import today_key as _common_today_key

def today_key():
    """兼容旧测试 monkeypatch domain_service.today_key：运行时优先走 domain_service 模块属性。"""
    import sys
    ds = sys.modules.get('domain.domain_service')
    return getattr(ds, 'today_key', _common_today_key)() if ds is not None else _common_today_key()


class TodoOpsMixin:
    def _save_todos(self, items, action, op_id):
        saved = self.store.replace_domain('todos', items, source='learn_apply',
                                          action=action, note=str(op_id or '')[:40], bump=True)
        return self._saved_rev(saved, '待办')

    def _todos(self):
        return self._list('todos')

    def _pick(self, items, op):
        """按 id 找；没有 id 就按名字兜底，同时命中多条不猜。"""
        oid = str(op.get('id') or '').strip()
        if oid:
            for t in items:
                if str(t.get('id') or '') == oid:
                    return t, 0
            return None, 0
        q = str(op.get('keyword') or op.get('text') or op.get('task') or '').strip()
        if not q:
            return None, -1
        opened = [t for t in items if not t.get('done')]
        exact = [t for t in opened if str(t.get('text') or '') == q]
        if len(exact) == 1:
            return exact[0], 1
        if len(exact) > 1:
            return None, len(exact)
        part = [t for t in opened if q in str(t.get('text') or '')]
        return (part[0] if len(part) == 1 else None), len(part)

    def _miss(self, op, fuzzy):
        label = str(op.get('text') or op.get('keyword') or op.get('task') or '')[:20]
        if fuzzy > 1:
            err = '有 %d 条都像「%s」，先说是哪一条' % (fuzzy, label)
        elif label and not op.get('id'):
            err = '找不到叫「%s」的待办' % label
        else:
            err = '这条待办已经不在了'
        return {'ok': False, 'code': 'E_NOTFOUND', 'err': err}

    def _op_todo_add(self, op):
        text = str(op.get('text') or '').strip()[:40]
        if not text:
            return {'ok': False, 'err': '待办内容空着'}
        sch = read_todo_schedule(op)
        if sch.get('err'):
            return {'ok': False, 'err': sch['err']}
        items = self._todos()
        # v211 / 总表 12.4：同文本 + 同一天（无日期视为同一无日期桶）且尚未完成，
        # 视为同一条，不再追加。op_id 幂等只挡同一次调用的重试，挡不住模型换 id 再说一遍。
        new_day = str(sch.get('date') or '')
        if not new_day and sch.get('at'):
            new_day = str(sch.get('at'))[:10]
        for ex in items:
            if ex.get('done') or str(ex.get('text') or '') != text:
                continue
            ex_day = str(ex.get('date') or '')
            if not ex_day and ex.get('at'):
                ex_day = str(ex.get('at'))[:10]
            if ex_day == new_day:
                return {'ok': True, 'already': True, 'id': ex.get('id'), 'text': text,
                        'date': ex_day,
                        'summary': '已经有一条没完成的「%s」了，不重复记' % text}
        t = {'id': new_id('t'), 'text': text, 'done': False, 'rev': 1}
        if sch.get('date'):
            t['date'] = sch['date']
        if sch.get('at'):
            t['at'] = sch['at']
        items.append(t)
        rev = self._save_todos(items, 'todo_add', op.get('op_id'))
        return {'ok': True, 'id': t['id'], 'text': t['text'], 'date': t.get('date', ''),
                'at': t.get('at', ''),
                'summary': '已添加「%s」%s' % (t['text'], ('（%s）' % t['date']) if t.get('date') else ''),
                'sync': {'domain': 'todos', 'items': items, 'rev': rev,
                         'touched': [t['id']], 'kind': 'todo_add'}}

    def _op_todo_done(self, op):
        items = self._todos()
        t, fuzzy = self._pick(items, op)
        if t is None:
            return self._miss(op, fuzzy)
        # v262：done=false 可把误点完成的待办恢复为未完成（UI 再点一次勾即可恢复）
        if op.get('done') is False:
            if not t.get('done'):
                return {'ok': True, 'already': True, 'id': t.get('id'),
                        'summary': '「%s」本来就没完成' % (t.get('text') or '')}
            t['done'] = False
            t.pop('doneAt', None)
            t['rev'] = int(t.get('rev') or 0) + 1
            rev = self._save_todos(items, 'todo_undo', op.get('op_id'))
            return {'ok': True, 'id': t.get('id'),
                    'summary': '已把「%s」恢复为未完成' % (t.get('text') or ''),
                    'sync': {'domain': 'todos', 'items': items, 'rev': rev,
                             'touched': [t.get('id')], 'kind': 'todo_undo'}}
        if t.get('done'):
            return {'ok': True, 'already': True, 'id': t.get('id'),
                    'summary': '「%s」早就完成了' % (t.get('text') or '')}
        t['done'] = True
        t['doneAt'] = int(time.time() * 1000)
        t['rev'] = int(t.get('rev') or 0) + 1
        if op.get('at'):
            t['focusAt'] = op.get('at')
        # v200 F1：待办挂在目标步骤上时，联动把该步标完成；全部步骤走完只在摘要里提示归档，
        # 不自动改目标状态（归档由人确认）。
        goal_hint = ''
        gid = t.get('goalId')
        if gid:
            gl = self._list('goals')
            g = next((x for x in gl if x.get('id') == gid), None)
            if g:
                steps = g.get('steps') or []
                si = t.get('stepIndex')
                if isinstance(si, int) and 0 <= si < len(steps) and not steps[si].get('done'):
                    steps[si]['done'] = True
                    self._save_goals(gl, 'todo_done', op.get('op_id'))
                    if steps and all(s.get('done') for s in steps):
                        goal_hint = '；目标「%s」的步骤都走完了，可以在记忆与目标里归档' % (g.get('title') or '')
        rev = self._save_todos(items, 'todo_done', op.get('op_id'))
        return {'ok': True, 'id': t.get('id'), 'summary': '已完成「%s」%s' % (t.get('text') or '', goal_hint),
                'data': {'goalHint': goal_hint},
                'sync': {'domain': 'todos', 'items': items, 'rev': rev,
                         'touched': [t.get('id')], 'kind': 'todo_done'}}

    def _op_todo_update(self, op):
        items = self._todos()
        t, fuzzy = self._pick(items, op)
        if t is None:
            return self._miss(op, fuzzy)
        sch = read_todo_schedule(op, t)
        if sch.get('err'):
            return {'ok': False, 'err': sch['err']}
        if op.get('text') is not None:
            better = str(op.get('text')).strip()[:40]
            if better:
                t['text'] = better
        if 'date' in sch:
            if sch['date']:
                t['date'] = sch['date']
            else:
                t.pop('date', None)
        if 'at' in sch and sch['at'] != (t.get('at') or ''):
            if sch['at']:
                t['at'] = sch['at']
            else:
                t.pop('at', None)
        t['rev'] = int(t.get('rev') or 0) + 1
        rev = self._save_todos(items, 'todo_update', op.get('op_id'))
        return {'ok': True, 'id': t.get('id'), 'text': t.get('text'), 'date': t.get('date', ''),
                'at': t.get('at', ''),
                'summary': '已保存「%s」%s' % (t.get('text'), ' · 不提醒' if sch.get('at') == '' else ''),
                'sync': {'domain': 'todos', 'items': items, 'rev': rev,
                         'touched': [t.get('id')], 'kind': 'todo_update'}}

    @staticmethod
    def _todo_entries(t):
        entries = t.get('entries')
        return [e for e in entries if isinstance(e, dict)] if isinstance(entries, list) else []

    def _entry_row(self, text):
        now = datetime.now()
        return {'id': new_id('te'), 'text': text[:120], 'done': False,
                'createdAt': int(time.time() * 1000),
                'at': now.strftime('%m-%d %H:%M')}

    def _find_entry(self, t, entry_id):
        eid = str(entry_id or '').strip()
        entries = self._todo_entries(t)
        if eid:
            return next((e for e in entries if str(e.get('id') or '') == eid), None)
        return entries[-1] if entries else None

    def _save_todo_entries(self, items, t, action, op_id):
        t['entries'] = self._todo_entries(t)
        t['rev'] = int(t.get('rev') or 0) + 1
        rev = self._save_todos(items, action, op_id)
        done_n = sum(1 for e in t['entries'] if e.get('done'))
        return rev, done_n, len(t['entries'])

    def _op_todo_entry_add(self, op):
        text = str(op.get('text') or op.get('content') or '').strip()
        if not text:
            return {'ok': False, 'err': '这条子项/进展写的是什么？'}
        items = self._todos()
        t, fuzzy = self._pick(items, op)
        if t is None:
            return self._miss(op, fuzzy)
        entry = self._entry_row(text)
        entries = self._todo_entries(t)
        entries.append(entry)
        t['entries'] = entries
        rev, done_n, total = self._save_todo_entries(
            items, t, 'todo_entry_add', op.get('op_id'))
        summary = '给「%s」补了一条进展（%d/%d）' % (t.get('text'), done_n, total)
        return {'ok': True, 'id': t.get('id'), 'entry': entry, 'summary': summary,
                'sync': {'domain': 'todos', 'items': items, 'rev': rev,
                         'touched': [t.get('id')], 'kind': 'todo_entry_add'}}

    def _op_todo_entry_toggle(self, op):
        items = self._todos()
        t, fuzzy = self._pick(items, op)
        if t is None:
            return self._miss(op, fuzzy)
        entry = self._find_entry(t, op.get('entry_id'))
        if entry is None:
            return {'ok': False, 'err': '这条子项不在了'}
        entry['done'] = not bool(entry.get('done'))
        entry['doneAt'] = int(time.time() * 1000) if entry['done'] else 0
        rev, done_n, total = self._save_todo_entries(
            items, t, 'todo_entry_toggle', op.get('op_id'))
        verb = '完成' if entry['done'] else '重新打开'
        summary = '「%s」的子项已%s（%d/%d）' % (t.get('text'), verb, done_n, total)
        return {'ok': True, 'id': t.get('id'), 'entry_id': entry.get('id'),
                'done': entry['done'], 'summary': summary,
                'sync': {'domain': 'todos', 'items': items, 'rev': rev,
                         'touched': [t.get('id')], 'kind': 'todo_entry_toggle'}}

    def _op_todo_entry_delete(self, op):
        items = self._todos()
        t, fuzzy = self._pick(items, op)
        if t is None:
            return self._miss(op, fuzzy)
        entry = self._find_entry(t, op.get('entry_id'))
        if entry is None:
            return {'ok': False, 'err': '这条子项不在了'}
        eid = entry.get('id')
        t['entries'] = [e for e in self._todo_entries(t) if e.get('id') != eid]
        rev, done_n, total = self._save_todo_entries(
            items, t, 'todo_entry_delete', op.get('op_id'))
        summary = '删掉「%s」的一条子项（剩 %d 条）' % (t.get('text'), total)
        return {'ok': True, 'id': t.get('id'), 'entry_id': eid, 'summary': summary,
                'sync': {'domain': 'todos', 'items': items, 'rev': rev,
                         'touched': [t.get('id')], 'kind': 'todo_entry_delete'}}

    def _op_todo_delete(self, op):
        items = self._todos()
        r = self._tool_find(items, op.get('keyword'), 'text', op.get('id'))
        if r['hit'] is None:
            msg = ('有好几条都对得上：' + '、'.join(r['cands'])) if r['many'] else '没找到这条待办'
            return {'ok': False, 'err': msg, 'summary': msg}
        hit = r['hit']
        items = [t for t in items if t.get('id') != hit.get('id')]
        rev = self._save_todos(items, 'todo_delete', op.get('op_id'))
        summary = '删掉了「%s」' % str(hit.get('text') or '')[:24]
        return {'ok': True, 'summary': summary,
                'sync': {'domain': 'todos', 'items': items, 'rev': rev,
                         'touched': [hit.get('id')], 'kind': 'todo_delete'}}
