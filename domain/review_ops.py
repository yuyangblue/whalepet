# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域 复习计划与阶段（由 DomainService 组合；对外入口仍是 apply(op)）。"""
from __future__ import annotations

from domain.domain_common import *
from domain.domain_common import today_key as _common_today_key


def today_key():
    """兼容旧测试 monkeypatch domain_service.today_key：运行时优先走 domain_service 模块属性。"""
    import sys
    ds = sys.modules.get('domain.domain_service')
    return getattr(ds, 'today_key', _common_today_key)() if ds is not None else _common_today_key()


class ReviewOpsMixin:
    def review_plans(self, today=None):
        """返回复习计划列表及今日/逾期统计；日期升序，未完成优先。"""
        tk = today or today_key()
        items = []
        for x in self._list('review_plans'):
            if not isinstance(x, dict):
                continue
            r = dict(x)
            remind = self._review_remind_at(r)
            legacy_at = str(r.get('at') or '')
            if legacy_at and not remind and not r.get('createdAt'):
                r['createdAt'] = legacy_at
            r['at'] = remind
            r['done'] = bool(r.get('done'))
            r.setdefault('subject', '')
            r.setdefault('chapter', '')
            r.setdefault('date', '')
            r.setdefault('note', '')
            r.setdefault('priority', 0)
            stages = []
            for s in (r.get('stages') if isinstance(r.get('stages'), list) else []):
                if not isinstance(s, dict) or not str(s.get('text') or '').strip():
                    continue
                stages.append({'id': str(s.get('id') or '') or new_id('rs'),
                               'text': str(s.get('text') or '').strip()[:120],
                               'done': bool(s.get('done')),
                               'doneAt': str(s.get('doneAt') or '') if s.get('done') else '',
                               'createdAt': str(s.get('createdAt') or '')})
            r['stages'] = stages
            records = []
            for e in (r.get('records') if isinstance(r.get('records'), list) else []):
                if isinstance(e, dict) and (e.get('at') or e.get('text')):
                    records.append(dict(e))
            r['records'] = records[-120:]
            r['stageTotal'] = len(stages)
            r['stageDone'] = sum(1 for s in stages if s.get('done'))
            items.append(r)
        items.sort(key=lambda r: (r['done'], str(r.get('date') or '9999'),
                                  str(r.get('at') or ''), str(r.get('subject') or '')))
        due = [r for r in items if not r['done'] and r['date'] and r['date'] <= tk]
        overdue = [r for r in items if not r['done'] and r['date'] and r['date'] < tk]
        return {
            'items': items,
            'due': due,
            'dueCount': len(due),
            'overdueCount': len(overdue),
            'doneCount': sum(1 for r in items if r['done']),
        }

    @staticmethod
    def _review_at_norm(at_raw, date):
        """把提醒时间规范成 YYYY-MM-DDTHH:MM；支持 HH:MM 与完整 YYYY-MM-DDTHH:MM。"""
        raw = str(at_raw or '').strip()
        if not raw:
            return '', None
        if re.match(r'^\d{1,2}:\d{2}$', raw):
            hh, mm = raw.split(':')
            h = int(hh)
            if not (0 <= h <= 23 and 0 <= int(mm) <= 59):
                return '', '提醒时间不对（要 24 小时制 HH:MM）'
            return '%sT%02d:%s' % (date, h, mm), None
        if _FULL_AT_RE.match(raw):
            d, hm = raw.split('T', 1)
            if parse_day(d) is None:
                return '', '提醒时间格式不对（要 HH:MM 或 YYYY-MM-DDTHH:MM）'
            if d != date:
                return '', '提醒时间和复习日期不在同一天'
            return raw, None
        return '', '提醒时间格式不对（要 HH:MM 或 YYYY-MM-DDTHH:MM）'

    @staticmethod
    def _review_remind_at(rec):
        raw = str((rec or {}).get('at') or '')
        return raw if _FULL_AT_RE.match(raw) else ''

    @classmethod
    def _review_norm(cls, op):
        """把一条复习计划输入规范成存储记录；返回 (record, err)。

        date 必填且必须是真实存在的 YYYY-MM-DD 日期；at 可选，为 HH:MM 或
        YYYY-MM-DDTHH:MM（与 date 同一天），空串表示不设提醒时间。
        """
        subject = str(op.get('subject') or '').strip()[:24]
        chapter = str(op.get('chapter') or '').strip()[:60]
        date = str(op.get('date') or '').strip()[:10]
        if not subject and not chapter:
            return None, '科目或章节至少填一个'
        if not date:
            return None, '复习日期必填（YYYY-MM-DD）'
        if parse_day(date) is None:
            return None, '复习日期格式不对（要 YYYY-MM-DD）'
        at, err = cls._review_at_norm(op.get('at'), date)
        if err:
            return None, err
        try:
            priority = max(0, min(2, int(op.get('priority') or 0)))
        except (TypeError, ValueError):
            priority = 0
        created = str(op.get('createdAt') or '').strip()
        if not created:
            created = datetime.now().isoformat(timespec='milliseconds')
        stages = []
        raw_stages = op.get('stages')
        if isinstance(raw_stages, list):
            for s in raw_stages[:30]:
                if isinstance(s, str):
                    st = {'text': s}
                elif isinstance(s, dict):
                    st = s
                else:
                    continue
                text = str(st.get('text') or '').strip()[:120]
                if not text:
                    continue
                done = bool(st.get('done'))
                stages.append({
                    'id': str(st.get('id') or '').strip() or new_id('rs'),
                    'text': text,
                    'done': done,
                    'doneAt': str(st.get('doneAt') or '') if done else '',
                    'createdAt': str(st.get('createdAt') or ''),
                })
        records = []
        raw_records = op.get('records')
        if isinstance(raw_records, list):
            for e in raw_records[-120:]:
                if isinstance(e, dict) and (e.get('at') or e.get('text')):
                    records.append(dict(e))
        rec = {
            'id': str(op.get('id') or '').strip() or new_id('rp'),
            'subject': subject,
            'chapter': chapter,
            'date': date,
            'note': str(op.get('note') or '').strip()[:200],
            'priority': priority,
            'done': bool(op.get('done')),
            'doneAt': str(op.get('doneAt') or ''),
            'at': at,
            'createdAt': created,
            'stages': stages,
            'records': records,
        }
        return rec, None

    def _op_review_add(self, op):
        rec, err = self._review_norm(op)
        if err:
            return {'ok': False, 'code': 'E_VALIDATION', 'err': err, 'summary': err}
        items = self._list('review_plans')
        items.append(rec)
        rev = self._save_domain('review_plans', items, 'review_add', op.get('op_id'))
        label = ' · '.join(x for x in (rec['subject'], rec['chapter']) if x)
        when = rec['date'] + ((' ' + rec['at'][11:16]) if rec['at'] else '')
        summary = '排了复习「%s」（%s）' % (label, when)
        return {'ok': True, 'summary': summary, 'data': {'id': rec['id'], 'item': dict(rec)},
                'sync': {'domain': 'review_plans', 'items': items, 'rev': rev, 'kind': 'review_add'}}

    def _op_review_update(self, op):
        rid = str(op.get('id') or '').strip()
        items = self._list('review_plans')
        hit = next((r for r in items if r.get('id') == rid), None)
        if hit is None:
            return {'ok': False, 'code': 'E_NOTFOUND', 'err': '没找到这条复习计划',
                    'summary': '没找到这条复习计划'}
        patch = {k: v for k, v in op.items()
                 if k in ('subject', 'chapter', 'date', 'note', 'priority', 'done', 'at')}
        base = {k: hit.get(k) for k in ('subject', 'chapter', 'date', 'note', 'priority', 'done')}
        base['id'] = rid
        base['at'] = patch['at'] if 'at' in patch else self._review_remind_at(hit)
        base['createdAt'] = str(hit.get('createdAt') or '')
        if not base['createdAt'] and hit.get('at') and not self._review_remind_at(hit):
            base['createdAt'] = str(hit.get('at'))
        base['doneAt'] = str(hit.get('doneAt') or '')
        base['stages'] = hit.get('stages') if isinstance(hit.get('stages'), list) else []
        base['records'] = hit.get('records') if isinstance(hit.get('records'), list) else []
        if 'done' in patch and bool(patch['done']) != bool(hit.get('done')):
            base['doneAt'] = datetime.now().isoformat(timespec='milliseconds') if bool(patch['done']) else ''
        if 'priority' in patch:
            base['priority'] = patch['priority']
        if 'done' in patch:
            base['done'] = patch['done']
        for k in ('subject', 'chapter', 'date', 'note'):
            if k in patch:
                base[k] = patch[k]
        norm, err = self._review_norm(base)
        if err:
            return {'ok': False, 'code': 'E_VALIDATION', 'err': err, 'summary': err}
        norm['id'] = rid
        norm['doneAt'] = base.get('doneAt') or ''
        idx = items.index(hit)
        items[idx] = norm
        rev = self._save_domain('review_plans', items, 'review_update', op.get('op_id'))
        return {'ok': True, 'summary': '改好了复习计划', 'data': {'id': rid, 'item': dict(norm)},
                'sync': {'domain': 'review_plans', 'items': items, 'rev': rev, 'kind': 'review_update'}}

    def _op_review_done(self, op):
        rid = str(op.get('id') or '').strip()
        items = self._list('review_plans')
        hit = next((r for r in items if r.get('id') == rid), None)
        if hit is None:
            return {'ok': False, 'code': 'E_NOTFOUND', 'err': '没找到这条复习计划',
                    'summary': '没找到这条复习计划'}
        done = bool(op.get('done', True))
        hit['done'] = done
        hit['doneAt'] = datetime.now().isoformat(timespec='milliseconds') if done else ''
        rev = self._save_domain('review_plans', items, 'review_done', op.get('op_id'))
        label = ' · '.join(x for x in (hit.get('subject'), hit.get('chapter')) if x)
        return {'ok': True, 'summary': ('复习完成：' if done else '重新排上：') + label,
                'data': {'id': rid, 'done': done},
                'sync': {'domain': 'review_plans', 'items': items, 'rev': rev, 'kind': 'review_done'}}

    def _op_review_delete(self, op):
        rid = str(op.get('id') or '').strip()
        items = self._list('review_plans')
        hit = next((r for r in items if r.get('id') == rid), None)
        if hit is None:
            return {'ok': False, 'code': 'E_NOTFOUND', 'err': '没找到这条复习计划',
                    'summary': '没找到这条复习计划'}
        items = [r for r in items if r.get('id') != rid]
        rev = self._save_domain('review_plans', items, 'review_delete', op.get('op_id'))
        return {'ok': True, 'summary': '删掉了这条复习计划', 'data': {'id': rid},
                'sync': {'domain': 'review_plans', 'items': items, 'rev': rev, 'kind': 'review_delete'}}

    @staticmethod
    def _review_log(plan, typ, text, **extra):
        recs = plan.get('records') if isinstance(plan.get('records'), list) else []
        item = {'at': datetime.now().isoformat(timespec='seconds'), 'type': typ,
                'text': str(text or '')[:120]}
        item.update(extra)
        recs.append(item)
        plan['records'] = recs[-120:]

    def _review_plan_for(self, op):
        rid = str(op.get('id') or op.get('plan_id') or op.get('planId') or '').strip()
        items = self._list('review_plans')
        hit = next((r for r in items if isinstance(r, dict)
                    and str(r.get('id') or '') == rid), None) if rid else None
        return items, hit

    def _op_review_stage_add(self, op):
        items, plan = self._review_plan_for(op)
        if plan is None:
            msg = '没找到这条复习计划'
            return {'ok': False, 'code': 'E_NOTFOUND', 'err': msg, 'summary': msg}
        text = str(op.get('text') or op.get('name') or '').strip()[:120]
        if not text:
            msg = '小阶段写点什么？'
            return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
        stages = plan.get('stages') if isinstance(plan.get('stages'), list) else []
        if len(stages) >= 30:
            msg = '小阶段最多 30 个'
            return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
        st = {'id': new_id('rs'), 'text': text, 'done': False, 'doneAt': '',
              'createdAt': datetime.now().isoformat(timespec='milliseconds')}
        stages.append(st)
        plan['stages'] = stages
        self._review_log(plan, 'stage_add', text, stageId=st['id'])
        rev = self._save_domain('review_plans', items, 'review_stage_add', op.get('op_id'))
        return {'ok': True, 'summary': '加了小阶段「%s」' % text,
                'data': {'id': plan.get('id'), 'stage': st},
                'sync': {'domain': 'review_plans', 'items': items, 'rev': rev,
                         'touched': [plan.get('id')], 'kind': 'review_stage_add'}}

    def _op_review_stage_toggle(self, op):
        items, plan = self._review_plan_for(op)
        if plan is None:
            msg = '没找到这条复习计划'
            return {'ok': False, 'code': 'E_NOTFOUND', 'err': msg, 'summary': msg}
        sid = str(op.get('stage_id') or op.get('stageId') or op.get('sid') or '').strip()
        stages = plan.get('stages') if isinstance(plan.get('stages'), list) else []
        st = next((s for s in stages if isinstance(s, dict)
                   and str(s.get('id') or '') == sid), None) if sid else None
        if st is None:
            msg = '这个小阶段找不到了'
            return {'ok': False, 'code': 'E_NOTFOUND', 'err': msg, 'summary': msg}
        if op.get('done') is None:
            done = not bool(st.get('done'))
        else:
            done = bool(op.get('done'))
        st['done'] = done
        st['doneAt'] = datetime.now().isoformat(timespec='milliseconds') if done else ''
        plan['stages'] = stages
        self._review_log(plan, 'stage_done' if done else 'stage_undo', st.get('text') or '',
                         stageId=st.get('id'))
        rev = self._save_domain('review_plans', items, 'review_stage_toggle', op.get('op_id'))
        label = ' · '.join(x for x in (str(plan.get('subject') or '').strip(),
                                        str(plan.get('chapter') or '').strip()) if x)
        summary = '小阶段「%s」%s%s' % (st.get('text') or '', '完成' if done else '重新打开',
                                      ('（' + label + '）') if label else '')
        return {'ok': True, 'summary': summary,
                'data': {'id': plan.get('id'), 'stage_id': st.get('id'), 'done': done,
                         'doneAt': st.get('doneAt')},
                'sync': {'domain': 'review_plans', 'items': items, 'rev': rev,
                         'touched': [plan.get('id')], 'kind': 'review_stage_toggle'}}

    def _op_review_stage_delete(self, op):
        items, plan = self._review_plan_for(op)
        if plan is None:
            msg = '没找到这条复习计划'
            return {'ok': False, 'code': 'E_NOTFOUND', 'err': msg, 'summary': msg}
        sid = str(op.get('stage_id') or op.get('stageId') or op.get('sid') or '').strip()
        stages = plan.get('stages') if isinstance(plan.get('stages'), list) else []
        st = next((s for s in stages if isinstance(s, dict)
                   and str(s.get('id') or '') == sid), None) if sid else None
        if st is None:
            msg = '这个小阶段找不到了'
            return {'ok': False, 'code': 'E_NOTFOUND', 'err': msg, 'summary': msg}
        plan['stages'] = [s for s in stages if s.get('id') != st.get('id')]
        self._review_log(plan, 'stage_del', st.get('text') or '', stageId=st.get('id'))
        rev = self._save_domain('review_plans', items, 'review_stage_delete', op.get('op_id'))
        return {'ok': True, 'summary': '删掉了小阶段「%s」' % (st.get('text') or ''),
                'data': {'id': plan.get('id'), 'stage_id': st.get('id')},
                'sync': {'domain': 'review_plans', 'items': items, 'rev': rev,
                         'touched': [plan.get('id')], 'kind': 'review_stage_delete'}}

    def _op_review_plan_ai(self, op):
        """AI 批量排期：一次落多条复习计划，按 (subject, chapter, date, at) 去重。

        同一天想排两轮同一章，给不同 at 时间即可共存；总结是同一套 op_id 幂等
        与域版本，不会重复排期或覆盖别的窗口的改动。
        """
        raw_items = op.get('items')
        if not isinstance(raw_items, list) or not raw_items:
            return {'ok': False, 'code': 'E_VALIDATION', 'err': '没有要排的复习条目',
                    'summary': '没有要排的复习条目'}
        if len(raw_items) > 60:
            return {'ok': False, 'code': 'E_VALIDATION', 'err': '一次最多排 60 条',
                    'summary': '一次最多排 60 条'}
        items = self._list('review_plans')

        def _key(r):
            return (str(r.get('subject') or ''), str(r.get('chapter') or ''),
                    str(r.get('date') or ''), self._review_remind_at(r))

        seen = {_key(r) for r in items if isinstance(r, dict)}
        added, skipped, invalid = [], 0, []
        for raw in raw_items:
            if not isinstance(raw, dict):
                invalid.append('条目不是对象')
                continue
            rec, err = self._review_norm(raw)
            if err:
                invalid.append(err)
                continue
            key = (rec['subject'], rec['chapter'], rec['date'], rec['at'])
            if key in seen:
                skipped += 1
                continue
            seen.add(key)
            rec['id'] = new_id('rp')
            items.append(rec)
            added.append({'id': rec['id'], 'subject': rec['subject'], 'chapter': rec['chapter'],
                          'date': rec['date'], 'at': rec['at']})
        data = {'added': added, 'skipped': skipped, 'invalid': len(invalid),
                'errors': invalid[:8]}
        if not added:
            if not skipped and invalid:
                summary = '没有可导入的复习条目：' + invalid[0]
            elif invalid:
                summary = '这些复习安排都已经存在，没有重复加（另有 %d 条格式不对被跳过）' % len(invalid)
            else:
                summary = '这些复习安排都已经存在，没有重复加'
            return {'ok': True, 'already': True, 'added': [], 'skipped': skipped,
                    'data': data, 'summary': summary}
        rev = self._save_domain('review_plans', items, 'review_plan_ai', op.get('op_id'))
        summary = '排了 %d 条复习计划%s%s' % (
            len(added),
            ('，跳过 %d 条重复' % skipped) if skipped else '',
            ('，%d 条格式不对被跳过' % len(invalid)) if invalid else '')
        return {'ok': True, 'summary': summary, 'data': data,
                'sync': {'domain': 'review_plans', 'items': items, 'rev': rev, 'kind': 'review_plan_ai'}}

    def _op_review_shift(self, op):
        """批量调整学习计划日期：
        - 默认整体平移：所有未完成/目标条目 date += days；
        - only_overdue=true：只处理逾期未完成的，新日期 = 今天 + days（days=0 即顺延到今天）；
        - ids 可限定只改这几条；include_done=true 才包含已完成条目。
        """
        try:
            days = int(op.get('days'))
        except (TypeError, ValueError):
            msg = '要平移几天？days 得是整数'
            return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
        if abs(days) > 3650:
            msg = 'days 超出范围（-3650 ~ 3650）'
            return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
        ids_raw = op.get('ids')
        idset = None
        if isinstance(ids_raw, list) and ids_raw:
            idset = {str(x).strip() for x in ids_raw if str(x).strip()}
        ov_raw = op.get('only_overdue', op.get('overdue'))
        only_overdue = ov_raw is True or str(ov_raw).strip().lower() in ('1', 'true', 'yes')
        include_done = op.get('include_done') is True or \
            str(op.get('include_done')).strip().lower() in ('1', 'true', 'yes')
        today = today_key()
        items = self._list('review_plans')
        changes = []
        new_items = []
        for r in items:
            if not isinstance(r, dict):
                new_items.append(r)
                continue
            old_date = str(r.get('date') or '')[:10]
            rec = dict(r)
            rid = str(r.get('id') or '')
            if idset is not None and rid not in idset:
                new_items.append(rec)
                continue
            if r.get('done') and not include_done:
                new_items.append(rec)
                continue
            base = None
            if only_overdue:
                if r.get('done'):
                    new_items.append(rec)
                    continue
                if not (old_date and old_date < today):
                    new_items.append(rec)
                    continue
                base = parse_day(today)
            else:
                base = parse_day(old_date)
                if base is None:
                    new_items.append(rec)
                    continue
            new_date = ymd(base + timedelta(days=days))
            if new_date == old_date:
                new_items.append(rec)
                continue
            rec['date'] = new_date
            remind = self._review_remind_at(rec)
            if remind and len(remind) >= 16:
                rec['at'] = new_date + remind[10:16]
            new_items.append(rec)
            changes.append({'id': rid, 'subject': r.get('subject') or '',
                            'chapter': r.get('chapter') or '',
                            'from': old_date, 'to': new_date,
                            'at': rec.get('at') or ''})
        if not changes:
            return {'ok': True, 'summary': '没有需要调整的学习计划',
                    'data': {'updated': 0, 'changes': [], 'ids': []}}
        rev = self._save_domain('review_plans', new_items, 'review_shift', op.get('op_id'))
        summary = '%s了 %d 条学习计划（%+d 天）' % (
            '顺延' if only_overdue else '平移', len(changes), days)
        return {'ok': True, 'summary': summary,
                'data': {'updated': len(changes), 'changes': changes,
                         'ids': [c['id'] for c in changes]},
                'sync': {'domain': 'review_plans', 'items': new_items, 'rev': rev,
                         'kind': 'review_shift'}}
