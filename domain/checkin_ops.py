# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域 打卡习惯（由 DomainService 组合；对外入口仍是 apply(op)）。"""
from __future__ import annotations

from domain.domain_common import *
from domain.domain_common import today_key as _common_today_key
import re


def today_key():
    """兼容旧测试 monkeypatch domain_service.today_key：运行时优先走 domain_service 模块属性。"""
    import sys
    ds = sys.modules.get('domain.domain_service')
    return getattr(ds, 'today_key', _common_today_key)() if ds is not None else _common_today_key()


def _norm_hm(raw):
    """把提醒时间规范成 HH:MM；空串表示不设提醒，返回 (hm, ok)。"""
    s = str(raw or '').strip()
    if not s:
        return '', True
    m = re.match(r'^(\d{1,2}):(\d{1,2})$', s)
    if not m:
        return '', False
    h, mi = int(m.group(1)), int(m.group(2))
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        return '', False
    return '%02d:%02d' % (h, mi), True


def _clean_plan(raw, prev_plan=None):
    """把订计划传进来的步骤列表规范成 [{'id','text'}]；返回 (plan, err)。"""
    if isinstance(raw, dict) and isinstance(raw.get('items'), list):
        raw = raw.get('items')
    if not isinstance(raw, list):
        return None, '计划要是一组步骤（文字列表）'
    out = []
    used = set()
    for it in raw[:30]:
        if isinstance(it, dict):
            text = str(it.get('text') if it.get('text') is not None else it.get('name') or '').strip()[:80]
            sid = str(it.get('id') or '').strip()[:32]
        else:
            text = str(it or '').strip()[:80]
            sid = ''
        if not text:
            continue
        if not sid or sid in used:
            sid = new_id('st')
        used.add(sid)
        out.append({'id': sid, 'text': text})
    return out, None


class CheckinOpsMixin:
    def _save_checkin_all(self, items, action, op_id):
        rev1 = self._save_domain('checkin_tasks', items, action, op_id)
        merged = {}
        for x in items:
            for k, v in (x.get('days') or {}).items():
                if v:
                    merged[k] = True
        saved = self.store.replace_domain('checkins', merged, source='learn_apply',
                                          action=action,
                                          note=str(op_id or '')[:40], bump=True)
        rev2 = self._saved_rev(saved, '打卡汇总')
        return rev1, [
            {'domain': 'checkin_tasks', 'items': items, 'rev': rev1, 'kind': action},
            {'domain': 'checkins', 'items': merged, 'rev': rev2, 'kind': action},
        ]

    def _write_checkin_note(self, t, day, text):
        notes = t.get('notes') if isinstance(t.get('notes'), dict) else {}
        text = str(text or '').strip()[:1000]
        prev = notes.get(day) if isinstance(notes.get(day), dict) else {}
        if text or prev.get('focusSec'):
            notes[day] = {
                'text': text,
                'at': prev.get('at') or datetime.now().isoformat(timespec='seconds'),
                'updatedAt': datetime.now().isoformat(timespec='seconds'),
                'focusSec': int(prev.get('focusSec') or 0),
            }
        else:
            notes.pop(day, None)
        t['notes'] = notes
        return text

    def _mark_checkin_for_focus(self, cid, op_id, sec=0, note=''):
        """打卡专注结束选「完成」时顺带打今天的卡；已打过则把本轮时长/反馈补记进当天详情。返回 (syncs, msg)。"""
        items = self._list('checkin_tasks')
        t = next((x for x in items if str(x.get('id') or '') == str(cid)), None)
        if t is None:
            return [], ''
        tk = today_key()
        days = t.get('days') if isinstance(t.get('days'), dict) else {}
        already = bool(days.get(tk))
        days[tk] = True
        t['days'] = days
        notes = t.get('notes') if isinstance(t.get('notes'), dict) else {}
        prev = notes.get(tk) if isinstance(notes.get(tk), dict) else {}
        text = str(prev.get('text') or '').strip()
        extra = str(note or '').strip()[:200]
        if extra and extra not in text:
            text = (text + '；' if text else '') + extra
        if int(sec or 0) > 0 or text:
            notes[tk] = {
                'text': text,
                'at': prev.get('at') or datetime.now().isoformat(timespec='seconds'),
                'updatedAt': datetime.now().isoformat(timespec='seconds'),
                'focusSec': int(prev.get('focusSec') or 0) + int(sec or 0),
            }
            t['notes'] = notes
        _rev1, syncs = self._save_checkin_all(items, 'focus_checkin_done', op_id)
        if already and not sec and not extra:
            return [], '打卡「%s」今天已经打过了' % str(t.get('name') or '')
        return syncs, ('打卡「%s」也打上了，本轮记录已存进打卡详情' if (sec or extra) else '打卡「%s」也打上了') % str(t.get('name') or '')

    def _op_checkin_add(self, op):
        name = str(op.get('name') or '').strip()
        if not name:
            msg = '这个打卡任务叫什么？'
            return {'ok': False, 'err': msg, 'summary': msg}
        detail = str(op.get('detail') if op.get('detail') is not None else (op.get('desc') or '')).strip()[:500]
        remind_at, ok_hm = _norm_hm(op.get('remindAt') if op.get('remindAt') is not None else op.get('remind_at'))
        if not ok_hm:
            msg = '提醒时间格式应为 HH:MM（24 小时制），如 21:30'
            return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
        items = self._list('checkin_tasks')
        if any(str(t.get('name') or '') == name for t in items):
            msg = '已经有「%s」这个打卡了' % name
            return {'ok': False, 'err': msg, 'summary': msg}
        plan, plan_err = _clean_plan(op.get('plan')) if op.get('plan') is not None else ([], None)
        if plan_err:
            return {'ok': False, 'code': 'E_VALIDATION', 'err': plan_err, 'summary': plan_err}
        t = {'id': new_id('ck'), 'name': name[:30], 'since': today_key(),
             'days': {}, 'detail': detail, 'remindAt': remind_at, 'notes': {},
             'plan': plan, 'planDays': {}}
        items.append(t)
        rev = self._save_domain('checkin_tasks', items, 'checkin_add', op.get('op_id'))
        summary = '加了打卡「%s」，今天就能打' % name
        if remind_at:
            summary += '（每天 %s 提醒）' % remind_at
        return {'ok': True, 'summary': summary,
                'data': {'id': t['id'], 'name': name[:30], 'detail': detail, 'remindAt': remind_at},
                'sync': {'domain': 'checkin_tasks', 'items': items, 'rev': rev, 'kind': 'checkin_add'}}

    def _op_checkin_mark(self, op):
        items = self._list('checkin_tasks')
        r = self._tool_find(items, op.get('keyword'), 'name', op.get('id'))
        if r['hit'] is None:
            msg = ('有好几个打卡任务像：' + '、'.join(r['cands'])) if r['many'] else '没这个打卡任务'
            return {'ok': False, 'err': msg, 'summary': msg}
        t = r['hit']
        day = str(op.get('date') or op.get('day') or '').strip()[:10] or today_key()
        if parse_day(day) is None:
            msg = '日期格式应为 YYYY-MM-DD'
            return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
        done_val = op.get('done')
        mark_done = not (done_val is False or str(done_val).strip().lower() in ('0', 'false', 'no', 'off'))
        days = t.get('days') if isinstance(t.get('days'), dict) else {}
        pdays = t.get('planDays') if isinstance(t.get('planDays'), dict) else {}
        plan = [p for p in (t.get('plan') or []) if isinstance(p, dict) and p.get('id')]
        already = bool(days.get(day))
        note_given = 'note' in op
        note_val = str(op.get('note') or '') if note_given else ''
        if mark_done:
            days[day] = True
            t['days'] = days
            if plan:
                # 有计划的打卡：直接打今天的卡等于把今天计划步骤全部勾完
                pdays[day] = [str(p['id']) for p in plan]
                t['planDays'] = pdays
            if note_given:
                self._write_checkin_note(t, day, note_val)
            _rev1, syncs = self._save_checkin_all(items, 'checkin_mark', op.get('op_id'))
            summary = ('「%s」%s 已打过了' % (t.get('name'), day)) if already else ('「%s」%s 打上了' % (t.get('name'), day))
            if note_given and note_val.strip():
                summary += '，已记下本次详情'
            cur_note = (t.get('notes') or {}).get(day, {}).get('text') or ''
            return {'ok': True, 'already': already, 'summary': summary,
                    'data': {'id': t.get('id'), 'day': day, 'note': cur_note},
                    'sync': syncs}
        days.pop(day, None)
        t['days'] = days
        if pdays.pop(day, None) is not None:
            t['planDays'] = pdays
        _rev1, syncs = self._save_checkin_all(items, 'checkin_mark', op.get('op_id'))
        msg = '取消了「%s」%s 的打卡' % (t.get('name'), day)
        return {'ok': True, 'summary': msg, 'data': {'id': t.get('id'), 'day': day, 'done': False}, 'sync': syncs}

    def _op_checkin_plan(self, op):
        """提前订好/修改某个打卡任务的按计划打卡步骤（有序列表）。"""
        items = self._list('checkin_tasks')
        r = self._tool_find(items, op.get('keyword'), 'name', op.get('id'))
        if r['hit'] is None:
            msg = ('有好几个打卡任务像：' + '、'.join(r['cands'])) if r['many'] else '没这个打卡任务'
            return {'ok': False, 'code': 'E_CONFLICT' if r['many'] else 'E_NOTFOUND', 'err': msg, 'summary': msg}
        t = r['hit']
        plan, plan_err = _clean_plan(op.get('plan'), t.get('plan'))
        if plan_err:
            return {'ok': False, 'code': 'E_VALIDATION', 'err': plan_err, 'summary': plan_err}
        keep_ids = {p['id'] for p in plan}
        t['plan'] = plan
        pdays = t.get('planDays') if isinstance(t.get('planDays'), dict) else {}
        if pdays:
            cleaned_days = {}
            for day, ids in pdays.items():
                keep = [str(x) for x in (ids or []) if str(x) in keep_ids]
                if keep:
                    cleaned_days[str(day)[:10]] = keep
            pdays = cleaned_days
        t['planDays'] = pdays
        rev = self._save_domain('checkin_tasks', items, 'checkin_plan', op.get('op_id'))
        name = str(t.get('name') or '')
        if plan:
            summary = '给「%s」订好了打卡计划：%d 步' % (name, len(plan))
        else:
            summary = '清空了「%s」的打卡计划' % name
        return {'ok': True, 'summary': summary,
                'data': {'id': t.get('id'), 'name': name, 'plan': plan},
                'sync': {'domain': 'checkin_tasks', 'items': items, 'rev': rev,
                         'kind': 'checkin_plan', 'touched': [t.get('id')]}}

    def _op_checkin_step(self, op):
        """按计划打卡：勾选/取消某天的某个计划步骤；全部步骤完成自动打上当天的卡。"""
        items = self._list('checkin_tasks')
        r = self._tool_find(items, op.get('keyword'), 'name', op.get('id'))
        if r['hit'] is None:
            msg = ('有好几个打卡任务像：' + '、'.join(r['cands'])) if r['many'] else '没这个打卡任务'
            return {'ok': False, 'code': 'E_CONFLICT' if r['many'] else 'E_NOTFOUND', 'err': msg, 'summary': msg}
        t = r['hit']
        plan = [p for p in (t.get('plan') or []) if isinstance(p, dict) and p.get('id')]
        if not plan:
            msg = '「%s」还没订计划，先订好步骤再按计划打卡' % str(t.get('name') or '')
            return {'ok': False, 'code': 'E_NO_PLAN', 'err': msg, 'summary': msg}
        day = str(op.get('date') or op.get('day') or '').strip()[:10] or today_key()
        if parse_day(day) is None:
            msg = '日期格式应为 YYYY-MM-DD'
            return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
        plan_ids = [str(p['id']) for p in plan]
        sid = str(op.get('step_id') or op.get('stepId') or '').strip()
        if not sid:
            raw_idx = op.get('step_index') if op.get('step_index') is not None else op.get('index')
            try:
                idx = int(raw_idx)
            except Exception:
                idx = -1
            if 0 <= idx < len(plan_ids):
                sid = plan_ids[idx]
        if sid not in plan_ids:
            msg = '要指定要勾选的计划步骤（step_id 或 step_index）'
            return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
        done_raw = op.get('done')
        mark_done = not (done_raw is False or str(done_raw).strip().lower() in ('0', 'false', 'no', 'off'))
        pdays = t.get('planDays') if isinstance(t.get('planDays'), dict) else {}
        cur = [str(x) for x in (pdays.get(day) or []) if str(x) in plan_ids]
        if mark_done:
            if sid not in cur:
                cur.append(sid)
        else:
            cur = [x for x in cur if x != sid]
        if cur:
            pdays[day] = cur
        else:
            pdays.pop(day, None)
        t['planDays'] = pdays
        all_done = len(cur) >= len(plan_ids)
        days = t.get('days') if isinstance(t.get('days'), dict) else {}
        if all_done:
            days[day] = True
        else:
            days.pop(day, None)
        t['days'] = days
        if 'note' in op and mark_done:
            self._write_checkin_note(t, day, str(op.get('note') or ''))
        _rev1, syncs = self._save_checkin_all(items, 'checkin_step', op.get('op_id'))
        name = str(t.get('name') or '')
        step_text = next((str(p.get('text') or '') for p in plan if str(p['id']) == sid), '')
        pos = plan_ids.index(sid) + 1
        if all_done:
            summary = '「%s」%s 的计划全部完成，打卡成功' % (name, day)
        elif mark_done:
            summary = '「%s」完成计划 %d/%d：%s' % (name, len(cur), len(plan_ids), step_text)
        else:
            summary = '取消了「%s」的计划步骤：%s' % (name, step_text)
        return {'ok': True, 'summary': summary,
                'data': {'id': t.get('id'), 'day': day, 'step_id': sid, 'step_text': step_text,
                         'step_pos': pos, 'steps_done': cur, 'steps_total': len(plan_ids),
                         'dayDone': all_done},
                'sync': syncs}

    def _op_checkin_update(self, op):
        items = self._list('checkin_tasks')
        r = self._tool_find(items, op.get('keyword'), 'name', op.get('id'))
        if r['hit'] is None:
            msg = ('有好几个打卡任务像：' + '、'.join(r['cands'])) if r['many'] else '没这个打卡任务'
            return {'ok': False, 'code': 'E_CONFLICT' if r['many'] else 'E_NOTFOUND', 'err': msg, 'summary': msg}
        t = r['hit']
        if 'name' in op:
            new = str(op.get('name') or '').strip()[:30]
            if not new:
                return {'ok': False, 'code': 'E_VALIDATION', 'err': '名字不能为空', 'summary': '名字不能为空'}
            if any(str(c.get('name') or '') == new and c.get('id') != t.get('id') for c in items):
                msg = '已经有「%s」这个打卡了' % new
                return {'ok': False, 'code': 'E_CONFLICT', 'err': msg, 'summary': msg}
            t['name'] = new
        if 'detail' in op:
            t['detail'] = str(op.get('detail') or '').strip()[:500]
        elif 'desc' in op:
            t['detail'] = str(op.get('desc') or '').strip()[:500]
        if 'remindAt' in op or 'remind_at' in op:
            raw_hm = op.get('remindAt') if op.get('remindAt') is not None else op.get('remind_at')
            hm, ok_hm = _norm_hm(raw_hm)
            if not ok_hm:
                msg = '提醒时间格式应为 HH:MM（24 小时制），如 21:30'
                return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
            t['remindAt'] = hm
        if 'note' in op:
            day = str(op.get('date') or op.get('day') or '').strip()[:10] or today_key()
            if parse_day(day) is None:
                msg = '日期格式应为 YYYY-MM-DD'
                return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
            self._write_checkin_note(t, day, str(op.get('note') or ''))
        rev = self._save_domain('checkin_tasks', items, 'checkin_update', op.get('op_id'))
        summary = '已更新打卡「%s」' % str(t.get('name') or '')
        return {'ok': True, 'summary': summary,
                'data': {'id': t.get('id'), 'name': t.get('name'), 'detail': t.get('detail') or '',
                         'remindAt': t.get('remindAt') or '', 'notes': t.get('notes') or {}},
                'sync': {'domain': 'checkin_tasks', 'items': items, 'rev': rev, 'kind': 'checkin_update',
                         'touched': [t.get('id')]}}

    def _op_checkin_rename(self, op):
        items = self._list('checkin_tasks')
        kw = op.get('keyword') or op.get('old_name') or op.get('from')
        r = self._tool_find(items, kw, 'name', op.get('id'))
        if r['hit'] is None:
            msg = ('有好几个打卡任务像：' + '、'.join(r['cands'])) if r['many'] else '没这个打卡任务'
            return {'ok': False, 'code': 'E_CONFLICT' if r['many'] else 'E_NOTFOUND',
                    'err': msg, 'summary': msg}
        t = r['hit']
        new = str(op.get('name') or op.get('new_name') or op.get('to') or '').strip()
        if not new:
            msg = '改成什么名字？'
            return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
        new = new[:30]
        if new == str(t.get('name') or ''):
            return {'ok': True, 'summary': '名字没变，还是「%s」' % new,
                    'data': {'id': t.get('id'), 'name': new}}
        if any(str(c.get('name') or '') == new and c.get('id') != t.get('id') for c in items):
            msg = '已经有「%s」这个打卡了' % new
            return {'ok': False, 'code': 'E_CONFLICT', 'err': msg, 'summary': msg}
        old = str(t.get('name') or '')
        t['name'] = new
        rev = self._save_domain('checkin_tasks', items, 'checkin_rename', op.get('op_id'))
        return {'ok': True, 'summary': '把打卡「%s」改成了「%s」' % (old, new),
                'data': {'id': t.get('id'), 'name': new, 'oldName': old},
                'sync': {'domain': 'checkin_tasks', 'items': items, 'rev': rev,
                         'kind': 'checkin_rename'}}

    def _op_checkin_delete(self, op):
        cid = str(op.get('id') or '').strip()
        items = self._list('checkin_tasks')
        hit = next((c for c in items if str(c.get('id') or '') == cid), None)
        if hit is None:
            return {'ok': False, 'err': '没找到这个打卡任务', 'summary': '没找到这个打卡任务'}
        items = [c for c in items if str(c.get('id') or '') != cid]
        rev1 = self._save_domain('checkin_tasks', items, 'checkin_delete', op.get('op_id'))
        # 重算 checkins 合并表：只保留还存在的任务打过的日子
        merged = {}
        for x in items:
            for k, v in (x.get('days') or {}).items():
                if v:
                    merged[k] = True
        saved = self.store.replace_domain('checkins', merged, source='learn_apply',
                                          action='checkin_delete',
                                          note=str(op.get('op_id') or '')[:40], bump=True)
        rev2 = self._saved_rev(saved, '打卡汇总')
        return {'ok': True, 'summary': '删掉了打卡「%s」' % str(hit.get('name') or ''),
                'data': {'id': cid},
                'sync': [{'domain': 'checkin_tasks', 'items': items, 'rev': rev1, 'kind': 'checkin_delete'},
                         {'domain': 'checkins', 'items': merged, 'rev': rev2, 'kind': 'checkin_delete'}]}
