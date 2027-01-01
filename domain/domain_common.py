# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域纯辅助函数与常量（无状态、无 IO），供 DomainService 与各 Mixin 共用。
从原 domain_service.py 抽出；domain_service.py 继续用 from domain_common import * 原名重导出。
"""
from __future__ import annotations

import re
import secrets
import threading
import time
from datetime import date, datetime, timedelta


class StoreWriteError(RuntimeError):
    """落盘失败：调用方必须收到失败，不能当成成功返回。"""


# 已经由 Python 接管的写入种类
PY_KINDS = ('todo_add', 'todo_update', 'todo_done', 'focus_recall', 'plan_apply',
            'focus_start', 'focus_pause', 'focus_resume', 'focus_end', 'focus_cancel', 'focus_decide',
  'focus_result_save',
            'memory_add', 'memory_delete', 'memory_update',
            'todo_delete', 'todo_entry_add', 'todo_entry_toggle', 'todo_entry_delete',
            'due_add', 'due_update', 'due_delete',
            'course_add', 'course_update', 'course_delete', 'inbox_ack',
            'mistake_add', 'mistake_update', 'mistake_delete', 'mistake_review',
            'checkin_add', 'checkin_mark', 'checkin_delete', 'checkin_rename', 'checkin_update',
            'checkin_plan', 'checkin_step',
            'schedule_add', 'schedule_update', 'schedule_delete',
            'goal_add', 'goal_update', 'goal_done', 'goal_delete',
            'persona_set', 'persona_undo', 'aff_sync',
            'day_log', 'daylog_add', 'diary_save',
            'sprint_start', 'sprint_day', 'sprint_check', 'sprint_report',
            # v246：学习平台 · 复习计划域（手动排期日历 + AI 批量排期）
            'review_add', 'review_update', 'review_done', 'review_delete', 'review_plan_ai',
            'review_shift',
            # v259：计划小阶段（打勾即记录）+ 关联计划的专注
            'review_stage_add', 'review_stage_toggle', 'review_stage_delete')

_AT_RE = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')
_SHORT_AT_RE = re.compile(r'^(\d{1,2}):([0-5]\d)$')
_FULL_AT_RE = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$')
_DAY_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')

WD_NAMES = ('一', '二', '三', '四', '五', '六', '日')


# ---------------------------------------------------------------- 小工具
def pad2(n):
    return '%02d' % int(n)


def ymd(d):
    return '%04d-%02d-%02d' % (d.year, d.month, d.day)


def today_key():
    return ymd(date.today())


def parse_day(ds):
    s = str(ds or '')[:10]
    if not _DAY_RE.match(s):
        return None
    try:
        return datetime.strptime(s, '%Y-%m-%d').date()
    except Exception:
        return None


def day_diff(ds):
    d = parse_day(ds)
    if d is None:
        return 0
    return (d - date.today()).days


def valid_todo_date(ds):
    return parse_day(ds) is not None


def hm2min(hm):
    p = str(hm or '00:00').split(':')
    if len(p) < 2:
        return -1
    try:
        h, m = int(p[0]), int(p[1])
    except Exception:
        return -1
    return h * 60 + m


def week_bounds(base=None):
    """本周一 / 本周日（周一为一周第一天）。"""
    d = base or date.today()
    mon = d - timedelta(days=d.weekday())
    return mon, mon + timedelta(days=6)


def current_week(week1):
    """DB.week1 是用户填的「第 1 周周一」，换算成第几周。"""
    d = parse_day(week1)
    if d is None:
        return None
    n = (date.today() - d).days // 7 + 1
    return n if 1 <= n <= 30 else None


def week_of_only_date(ds, week1):
    a, b = parse_day(week1), parse_day(ds)
    if a is None or b is None:
        return None
    n = (b - a).days // 7 + 1
    return n if 1 <= n <= 30 else None


def course_active(c, week, date_key=None, week1=''):
    """和 app.js 的 courseActive 同一套规则：单次事件只在那天出现。"""
    if not isinstance(c, dict):
        return False
    only = str(c.get('onlyDate') or '')
    if only:
        if date_key:
            return str(date_key) == only
        w = week_of_only_date(only, week1)
        return True if w is None else w == week
    weeks = c.get('weeks') or []
    if not week or not weeks:
        return True
    try:
        return int(week) in [int(x) for x in weeks]
    except Exception:
        return str(week) in [str(x) for x in weeks]


def todo_when(t):
    if t.get('date'):
        dd = day_diff(t.get('date'))
        if dd < 0:
            return '逾期 %d 天' % (-dd)
        return '今天' if dd == 0 else ('明天' if dd == 1 else '')
    at = str(t.get('at') or '')
    if at:
        dd = day_diff(at[:10])
        if dd > 1:
            return at[:10] + ' ' + at[11:16]
        head = '逾期 ' if dd < 0 else ('今天 ' if dd == 0 else '明天 ')
        return head + at[11:16]
    return ''


_FOCUS_IMG_RE = re.compile(r'^focus/[a-f0-9]{16,64}\.(?:jpg|jpeg|png|webp|gif)$')


def clean_focus_result(val):
    """专注成果：可只写文字、只传图片、或都为空（视为清空）。"""
    if not isinstance(val, dict):
        return {}
    text = str(val.get('text') or '').strip()[:1000]
    imgs, seen = [], set()
    raw_imgs = val.get('images') if isinstance(val.get('images'), list) else []
    for im in raw_imgs:
        if not isinstance(im, dict):
            continue
        file = str(im.get('file') or '').strip()
        if not _FOCUS_IMG_RE.match(file) or file in seen:
            continue
        seen.add(file)
        imgs.append({'file': file,
                     'name': str(im.get('name') or '')[:120],
                     'mime': str(im.get('mime') or '')[:40]})
        if len(imgs) >= 6:
            break
    if not text and not imgs:
        return {}
    out = {'text': text, 'images': imgs}
    if val.get('updatedAt'):
        out['updatedAt'] = str(val.get('updatedAt'))[:40]
    return out


def focus_result_view(val):
    d = clean_focus_result(val)
    return {'text': d.get('text', ''), 'images': d.get('images', []),
            'updatedAt': d.get('updatedAt', '')}


def new_id(prefix='t'):
    return prefix + format(int(time.time() * 1000), 'x') + secrets.token_hex(2)


def trim_text(s, n=26):
    t = re.sub(r'\s+', ' ', str('' if s is None else s)).strip()
    k = n or 26
    return t[:k] if len(t) > k else t


MISTAKE_KINDS = ('mistake', 'doubt')
MISTAKE_KIND_LABELS = {'mistake': '错题', 'doubt': '疑惑'}


def mistake_kind(v):
    """错题与疑惑共用一本：mistake=做错的题（默认），doubt=没弄懂的疑惑。"""
    s = str(v or '').strip().lower()
    if s in ('doubt', 'question', '疑惑', '疑问', '不会'):
        return 'doubt'
    return 'mistake'


def mistake_kind_label(v):
    return MISTAKE_KIND_LABELS.get(mistake_kind(v), '错题')


def mistake_category(v):
    """分类标签（单选，可空）：如 概念 / 计算 / 审题 / 思路 / 公式 / 其他，也允许自定义。"""
    s = str(v or '').strip().lstrip('#').strip()
    return s[:12]


def mistake_tags(v):
    """标签（多选，最多 8 个、每个 ≤12 字）；接受数组或逗号/#/空格分隔的字符串。"""
    if isinstance(v, str):
        raw = re.split(r'[\s,，;；#]+', v)
    elif isinstance(v, (list, tuple, set)):
        raw = list(v)
    else:
        raw = []
    out = []
    for x in raw:
        s = str(x or '').strip().lstrip('#').strip()[:12]
        if s and s not in out:
            out.append(s)
        if len(out) >= 8:
            break
    return out


def mistake_due(items, day):
    t = str(day or '')
    out = []
    for m in (items or []):
        if not isinstance(m, dict) or m.get('archived'):
            continue
        nxt = str(m.get('next') or m.get('nextDue') or m.get('due') or '')
        if nxt and nxt <= t:
            out.append(m)
    return out


# 错题间隔复习（port 自 pure.js MISTAKE_GAP / mistakeNext / mistakeReview）
MISTAKE_GAP = [1, 3, 7, 15, 30]


def day_add(day, n):
    p = str(day or '').split('-')
    try:
        d = date(int(p[0]), int(p[1]), int(p[2])) + timedelta(days=int(n or 0))
    except (ValueError, IndexError):
        return str(day or '')
    return ymd(d)


def mistake_stage(m):
    try:
        s = int(m.get('stage') or 0)
    except (TypeError, ValueError):
        s = 0
    return max(0, min(len(MISTAKE_GAP), s))


def mistake_next(stage, from_day):
    try:
        s = int(stage or 0)
    except (TypeError, ValueError):
        s = 0
    s = max(0, min(len(MISTAKE_GAP) - 1, s))
    return day_add(from_day, MISTAKE_GAP[s])


def mistake_review(m, day):
    s = mistake_stage(m) + 1
    if s >= len(MISTAKE_GAP):
        return {'stage': s, 'next': '', 'done': True, 'gap': 0}
    return {'stage': s, 'next': mistake_next(s, day), 'done': False, 'gap': MISTAKE_GAP[s]}


# 定时任务（port 自 app.js schedNorm / schedWhen）
WEEKDAY_CN = ['', '一', '二', '三', '四', '五', '六', '日']


def _hm_ok(s):
    return bool(re.fullmatch(r'(?:[01]?[0-9]|2[0-3]):[0-5][0-9]', str(s or '').strip()))


def _hm_pad(s):
    p = str(s or '').strip().split(':')
    return pad2(int(p[0])) + ':' + p[1]


def sched_norm(r):
    x = dict(r or {})
    if not x.get('id'):
        x['id'] = new_id('sc')
    x['title'] = str(x.get('title') or '定时任务')[:30]
    kind = x.get('kind')
    x['kind'] = kind if kind in ('daily', 'weekly', 'once', 'interval') else 'daily'
    x['action'] = 'local' if x.get('action') == 'local' else 'say'
    t = str(x.get('time') or '').strip()
    x['time'] = _hm_pad(t) if _hm_ok(t) else ''
    days = []
    for n in (x.get('days') if isinstance(x.get('days'), list) else []):
        try:
            n = int(n)
        except (TypeError, ValueError):
            continue
        if 1 <= n <= 7:
            days.append(n)
    x['days'] = days
    try:
        ev = int(round(float(x.get('every') or 60)))
    except (TypeError, ValueError):
        ev = 60
    x['every'] = max(1, ev)
    win = x.get('window')
    x['window'] = win if (isinstance(win, list) and len(win) == 2) else ['00:00', '23:59']
    x['prompt'] = str(x.get('prompt') or '')[:300]
    x['catchUp'] = bool(x.get('catchUp'))
    x['quiet'] = bool(x.get('quiet'))
    if x['kind'] == 'once':
        d = str(x.get('date') or '').strip()
        x['at'] = (d + 'T' + x['time'] + ':00') if (re.match(r'^\d{4}-\d{2}-\d{2}$', d) and x['time']) \
            else str(x.get('at') or '')
    if x.get('enabled') is None:
        x['enabled'] = True
    return x


def sched_when(r):
    kind = r.get('kind')
    if kind == 'daily':
        return '每天 ' + str(r.get('time') or '')
    if kind == 'weekly':
        wd = '、'.join(WEEKDAY_CN[d] for d in (r.get('days') or []) if 1 <= int(d) <= 7)
        return '每周' + wd + ' ' + str(r.get('time') or '')
    if kind == 'once':
        return str(r.get('at') or '').replace('T', ' ')[5:16]
    return '每 %s 分钟' % r.get('every')


# 目标（port 自 app.js goalNew / goalProgress / goalFind）
def goal_new(title, why, steps):
    now_ms = int(time.time() * 1000)
    return {'id': new_id('g'), 'title': str(title or '').strip()[:60],
            'why': str(why or '')[:200], 'status': 'active',
            'createdAt': now_ms, 'updatedAt': now_ms,
            'steps': [{'text': str(s)[:80], 'done': False}
                      for s in (steps if isinstance(steps, list) else []) if s][:12]}


def goal_progress(g):
    steps = g.get('steps') or []
    if not steps:
        return '完成' if g.get('status') == 'done' else '进行中'
    return '%d/%d 步' % (len([s for s in steps if s.get('done')]), len(steps))


def goal_find(items, kw):
    k = str(kw or '').strip()
    if not k:
        return {'hit': None, 'many': 0, 'cands': []}
    exact = [g for g in items if g.get('title') == k]
    if len(exact) == 1:
        return {'hit': exact[0], 'many': 1, 'cands': []}
    part = [g for g in items if k in str(g.get('title') or '')]
    if len(part) == 1:
        return {'hit': part[0], 'many': 1, 'cands': []}
    return {'hit': None, 'many': len(part), 'cands': [g.get('title') for g in part[:4]]}


# ---------------------------------------------------------------- 性格四件套（port 自 app.js v136 personaApply）
PERSONA_DEF = {'nick': '', 'tone': 'warm', 'cling': 1, 'extra': ''}
PERSONA_TONES = ('warm', 'calm', 'cool')
PERSONA_TONE_LABEL = {'warm': '黏人', 'calm': '平和', 'cool': '干脆'}
PERSONA_CLING_LABEL = ('从不', '偶尔', '常常')

# v201 内核层：写死在代码里，不可改、设置页只读展示。
# 定「她是谁」——认你、不装、不谄媚、说话有分寸；表达层（口癖/称呼/撒娇频率/偏好）
# 才是她自己能改的部分。
PERSONA_CORE = ['认你', '不装', '不谄媚', '说话有分寸']
PERSONA_EXTRA_MAX = 300
PERSONA_LOG_KEEP = 20
AFFINITY_MIN, AFFINITY_MAX = 0, 100


def _norm_log(value):
    if not isinstance(value, list):
        return []
    out = []
    for e in value:
        if isinstance(e, dict) and e.get('what'):
            out.append({'at': str(e.get('at') or '')[:20],
                        'what': str(e.get('what'))[:120],
                        'why': str(e.get('why') or '')[:120],
                        'snapshot': e.get('snapshot') if isinstance(e.get('snapshot'), dict) else None})
    return out[-PERSONA_LOG_KEEP:]


def _norm_affinity(value):
    try:
        a = int(value)
    except (TypeError, ValueError):
        a = 0
    return max(AFFINITY_MIN, min(AFFINITY_MAX, a))


AFF_DAY_CAP = 14
_AFF_DAY_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def aff_norm(value):
    """关系值的每日上限台账（对应前端 DB.aff）。

    v 0..100；gain 为当天已涨；day 为 gain 所属日期；lastDay 为最后互动日（用于跨天衰减）。
    兼容旧版裸数字 affinity。
    """
    if isinstance(value, bool):
        value = 0
    if isinstance(value, (int, float)):
        return {'v': _norm_affinity(value), 'gain': 0, 'day': '', 'lastDay': ''}
    if not isinstance(value, dict):
        return {'v': 0, 'gain': 0, 'day': '', 'lastDay': ''}

    def _int(key, lo, hi):
        try:
            n = int(value.get(key) or 0)
        except (TypeError, ValueError):
            n = 0
        return max(lo, min(hi, n))

    day = str(value.get('day') or '')[:10]
    last_day = str(value.get('lastDay') or '')[:10]
    if not _AFF_DAY_RE.match(day):
        day = ''
    if not _AFF_DAY_RE.match(last_day):
        last_day = ''
    return {'v': _int('v', AFFINITY_MIN, AFFINITY_MAX),
            'gain': _int('gain', 0, AFF_DAY_CAP),
            'day': day, 'lastDay': last_day}


def persona_norm(value):
    """把库里或老档里的性格设定收敛成四件套 + 留痕 + 关系值；坏值退回默认，不回抛。"""
    p = value if isinstance(value, dict) else {}
    nick = p.get('nick')
    nick = nick.strip()[:12] if isinstance(nick, str) else PERSONA_DEF['nick']
    tone = p.get('tone')
    tone = tone if tone in PERSONA_TONES else PERSONA_DEF['tone']
    try:
        cling = int(p.get('cling'))
    except (TypeError, ValueError):
        cling = -1
    # 0 是合法值（从不撒娇），不能拿 `or 1` 兜底，不然「从不」会变成「偶尔」
    if cling not in (0, 1, 2):
        cling = PERSONA_DEF['cling']
    extra = p.get('extra')
    extra = extra.strip()[:PERSONA_EXTRA_MAX] if isinstance(extra, str) else PERSONA_DEF['extra']
    raw_aff = p.get('aff')
    aff = aff_norm(raw_aff)
    # aff 对象缺 v（或根本是旧档）时，用旧标量 affinity 兜底，保持一致
    if not isinstance(raw_aff, dict) or raw_aff.get('v') is None:
        aff['v'] = _norm_affinity(p.get('affinity'))
    return {'nick': nick, 'tone': tone, 'cling': cling, 'extra': extra,
            'log': _norm_log(p.get('log')),
            'aff': aff, 'affinity': aff['v']}


def persona_snapshot(p):
    """改动前的表达层快照，撤回时整份还原（不含 log/affinity）。"""
    p = persona_norm(p)
    return {'nick': p['nick'], 'tone': p['tone'], 'cling': p['cling'], 'extra': p['extra']}


def persona_apply(cur, args):
    """面板四件套：只改传来的字段，空串表示清掉；返回 (新配置, 改动说明)。

    每次改动留一条痕：改了什么、什么时候、因为你哪句话；带改动前快照，可一键撤回。
    """
    p = persona_norm(cur)
    a = args if isinstance(args, dict) else {}
    snapshot = persona_snapshot(p)
    changed = []
    if a.get('nick') is not None:
        v = str(a.get('nick') or '').strip()[:12]
        if v != p['nick']:
            p['nick'] = v
            changed.append('叫你' + v if v else '称呼恢复默认')
    tone = str(a.get('tone') or '')
    if tone in PERSONA_TONES and tone != p['tone']:
        p['tone'] = tone
        changed.append('语气=' + PERSONA_TONE_LABEL[tone])
    if a.get('cling') is not None and str(a.get('cling')) != '':
        try:
            cl = int(str(a.get('cling')))
        except (TypeError, ValueError):
            cl = None
        if cl in (0, 1, 2) and cl != p['cling']:
            p['cling'] = cl
            changed.append('撒娇=' + PERSONA_CLING_LABEL[cl])
    if a.get('extra') is not None:
        v = str(a.get('extra') or '').strip()[:PERSONA_EXTRA_MAX]
        if v != p['extra']:
            p['extra'] = v
            changed.append('设定已更新' if v else '设定已清空')
    if changed:
        p['log'].append({'at': time.strftime('%Y-%m-%d %H:%M'),
                         'what': '、'.join(changed),
                         'why': str(a.get('why') or '').strip()[:120],
                         'snapshot': snapshot})
        p['log'] = p['log'][-PERSONA_LOG_KEEP:]
    return p, changed


def persona_undo(cur):
    """撤回上一条表达层改动；返回 (新配置, 是否成功, 说明)。"""
    p = persona_norm(cur)
    if not p['log']:
        return p, False, '还没有可以撤回的改动'
    last = p['log'].pop()
    snap = last.get('snapshot') or {}
    for k in ('nick', 'tone', 'cling', 'extra'):
        if k in snap:
            p[k] = snap[k]
    return p, True, '已撤回：' + (last.get('what') or '上一条改动')


# ---------------------------------------------------------------- 记忆文本（port 自 app.js v120 记忆文件模型）
def mem_key(text):
    return re.sub(r'\s+', ' ', str('' if text is None else text)).strip()


def mem_head():
    return ('# 鲸鱼娘的记事本\n\n'
            '> 这个文件它自己会读也会写。想让它记住什么，直接加一行「- 内容」就行。\n\n'
            '## 记住的事\n')


def mem_norm_text(text):
    t = str('' if text is None else text).replace('\r\n', '\n').strip()
    if not t:
        t = mem_head()
    if '## 记住的事' not in t:
        t += '\n\n## 记住的事\n'
    t = re.sub(r'## 记住的事[ \t]*(?=-)', '## 记住的事\n', t)
    return re.sub(r'\s+$', '', t) + '\n'


def mem_lines(text):
    out = []
    for l in str('' if text is None else text).split('\n'):
        if re.match(r'^\s*-\s+\S', l):
            s = re.sub(r'^\s*-\s+', '', l).strip()
            if s:
                out.append(s)
    return out


def mem_deleted_keys(items):
    out = {}
    for x in items:
        if isinstance(x, dict) and x.get('deleted') and x.get('text'):
            out[mem_key(x['text'])] = 1
    return out


def mem_strip_deleted(text, items):
    dead = mem_deleted_keys(items)
    keep = []
    for line in str('' if text is None else text).split('\n'):
        m = re.match(r'^\s*-\s+(.+?)\s*$', line)
        if m and dead.get(mem_key(m.group(1))):
            continue
        keep.append(line)
    return '\n'.join(keep)


def mem_active(items):
    return [x for x in items if isinstance(x, dict) and not x.get('deleted')]


def mem_add_item(items, text, source, attrs=None):
    line = mem_key(str('' if text is None else text)[:200])
    if not line:
        return None
    extra = attrs if isinstance(attrs, dict) else {}
    for it in items:
        if isinstance(it, dict) and it.get('deleted') and mem_key(it.get('text')) == line:
            it['deleted'] = False
    for it in mem_active(items):
        if mem_key(it.get('text')) == line:
            # 同一事实被不同来源再次确认时，保留最高权重/置信并合并标签，不新建重复行。
            try:
                it['weight'] = max(int(it.get('weight') or 3), int(extra.get('weight') or 3))
                it['confidence'] = max(float(it.get('confidence') or 0.6),
                                       float(extra.get('confidence') or 0.6))
            except (TypeError, ValueError):
                pass
            for key in ('tags', 'aliases'):
                old = it.get(key) if isinstance(it.get(key), list) else []
                new = extra.get(key) if isinstance(extra.get(key), list) else []
                merged = list(dict.fromkeys([str(x) for x in old + new if str(x or '').strip()]))
                it[key] = merged
            for key in ('diaryKey', 'diaryDay', 'facts'):
                if extra.get(key) not in (None, '', [], {}):
                    it[key] = extra.get(key)
            if source and not it.get('source'):
                it['source'] = source
            return it
    try:
        weight = int(extra.get('weight') or 3)
        confidence = float(extra.get('confidence') if extra.get('confidence') is not None else 0.6)
    except (TypeError, ValueError):
        weight, confidence = 3, 0.6
    it = {'id': 'm' + format(int(time.time() * 1000), 'x') + secrets.token_hex(1),
          'text': line, 'kind': str(extra.get('kind') or 'fact'),
          'tags': [str(x) for x in extra.get('tags', []) if str(x or '').strip()] if isinstance(extra.get('tags', []), list) else [],
          'aliases': [str(x) for x in extra.get('aliases', []) if str(x or '').strip()] if isinstance(extra.get('aliases', []), list) else [],
          'confidence': max(0.0, min(1.0, confidence)), 'weight': max(1, min(5, weight)),
          'createdAt': datetime.now().isoformat(), 'lastUsedAt': None,
          'uses': 0, 'source': source or 'chat', 'expiresAt': extra.get('expiresAt'),
          'diaryKey': str(extra.get('diaryKey') or ''),
          'diaryDay': str(extra.get('diaryDay') or ''),
          'facts': extra.get('facts') if isinstance(extra.get('facts'), dict) else {},
          'deleted': False, 'deletedAt': None}
    items.append(it)
    return it


def mem_find_item(items, keyword, want_id=''):
    want = str(want_id or '')
    active = mem_active(items)
    if want:
        hit = next((x for x in active if x.get('id') == want), None)
        return {'item': hit, 'many': 0, 'cands': []}
    kw = mem_key(keyword)
    if not kw:
        return {'item': None, 'many': 0, 'cands': []}
    exact = [x for x in active if mem_key(x.get('text')) == kw]
    if len(exact) == 1:
        return {'item': exact[0], 'many': 1, 'cands': []}
    slim_kw = re.sub(r'\s+', '', kw)
    part = [x for x in active if slim_kw in re.sub(r'\s+', '', mem_key(x.get('text')))]
    if len(part) == 1:
        return {'item': part[0], 'many': 1, 'cands': []}
    return {'item': None, 'many': len(part), 'cands': [x.get('text') for x in part[:4]]}


def read_todo_schedule(op, prev=None):
    """port 自 app.js 的 readTodoSchedule：日期/提醒分开校验，clear_at 只清提醒。"""
    op = op or {}
    out = {}
    if 'date' in op:
        ds = str(op.get('date') or '').strip()
        if ds and not valid_todo_date(ds):
            return {'err': '待办日期不正确'}
        out['date'] = ds
    if op.get('clear_at'):
        out['at'] = ''
        return out
    if 'at' in op:
        at = str(op.get('at') or '').strip()
        m = _SHORT_AT_RE.match(at)
        if m:
            base = out.get('date') or str((prev or {}).get('date') or '') or today_key()
            at = base + 'T' + pad2(int(m.group(1))) + ':' + m.group(2)
        if at and (not _FULL_AT_RE.match(at) or not valid_todo_date(at[:10])
                   or not _AT_RE.match(at[11:])):
            return {'err': '请填写完整的提醒日期和时间'}
        out['at'] = at
    return out


def next_class_info(courses, week1, now=None):
    """port 自 app.js 的 nextCourseInfo：从今天起找最近一节还有的课。"""
    now = now or datetime.now()
    week = current_week(week1)
    now_min = now.hour * 60 + now.minute
    dow = now.isoweekday()
    book = [c for c in (courses or []) if isinstance(c, dict)
            and not c.get('tba') and c.get('start')
            and course_active(c, week, None, week1)]
    for off in range(7):
        day = now.date() + timedelta(days=off)
        day_no = ((dow - 1 + off) % 7) + 1
        ds = ymd(day)
        cand = [c for c in book
                if int(c.get('day') or 0) == day_no
                and course_active(c, week, ds, week1)
                and (off > 0 or hm2min(c.get('start')) > now_min)]
        cand.sort(key=lambda c: hm2min(c.get('start')))
        if cand:
            return {'c': cand[0], 'off': off, 'day': day_no}
    return None


# ---------------------------------------------------------------- 今晚计划
def plan_evening(ctx):
    """port 自 pure.js 的 planEvening。纯函数：不碰模型，也不写数据。"""
    c = ctx or {}
    now = c.get('now') or {}
    today = str(now.get('date') or '')
    win = c.get('window') or {}
    from_ = hm2min(win.get('from') or '19:30')
    to_ = hm2min(win.get('to') or '22:30')
    now_min = hm2min(now.get('hm'))
    is_today = c.get('isToday') is not False and (not c.get('date') or c.get('date') == today)
    if is_today and now_min >= 0 and now_min > from_:
        from_ = now_min

    def to_hm(n):
        return pad2(n // 60) + ':' + pad2(round(n % 60))

    if from_ < 0 or to_ < 0 or to_ - from_ < 45:
        left = max(0, to_ - from_) if (to_ >= 0 and from_ >= 0) else 0
        reason = ('现在到 %s 只剩 %d 分钟，排不进一个 45 分钟；把结束时间往后调一点就行。'
                  % (to_hm(to_), left)) if (is_today and now_min > hm2min(win.get('from') or '19:30')) \
            else '这段时间太短，排不进一个 45 分钟'
        return {'ok': False, 'needAdjust': True, 'reason': reason, 'blocks': [], 'conflicts': [],
                'window': {'from': to_hm(from_) if from_ >= 0 else '', 'to': to_hm(to_) if to_ >= 0 else ''}}

    BLOCK, GAP, MAXN = 45, 10, 4
    busy = []
    for x in (c.get('courses') or []):
        if not isinstance(x, dict) or not x.get('start'):
            continue
        if int(x.get('day') or 0) != int(now.get('dow') or 0):
            continue
        a = hm2min(x.get('start'))
        if a < 0:
            continue
        b = hm2min(x.get('end')) if x.get('end') else a + 95
        if b <= a:
            b = a + 95
        if b > from_:
            busy.append({'a': a, 'b': b, 'name': x.get('name') or ''})

    cands = []
    mk = [m for m in (c.get('mistakes') or []) if isinstance(m, dict) and m.get('id')]
    if mk:
        subs = []
        for m in mk:
            s = str(m.get('subject') or '').strip()
            if s and s not in subs:
                subs.append(s)
        cands.append({'id': '', 'text': trim_text('过错题 %d 道%s' % (
            len(mk), ('：' + '、'.join(subs)) if subs else ''), 24),
            'w': -1, 'date': today, 'mkIds': [m.get('id') for m in mk][:8]})
    for t in (c.get('todos') or []):
        if not isinstance(t, dict) or t.get('done'):
            continue
        d = str(t.get('date') or '')
        overdue = bool(d) and d < today
        is_today_t = (not d) or d == today
        if not overdue and not is_today_t:
            continue
        cands.append({'id': t.get('id') or '', 'text': trim_text(t.get('text'), 24),
                      'w': 0 if overdue else (1 if t.get('at') else 2), 'date': d})
    # v200 F1：目标未完成步骤排在「过期待办之后、今日待办之前」，块带 goalId/stepIndex，
    # 勾掉对应待办时联动标步骤完成。
    for g in (c.get('goals') or []):
        if not isinstance(g, dict) or g.get('status') == 'done':
            continue
        for si, s in enumerate(g.get('steps') or []):
            if not isinstance(s, dict) or s.get('done'):
                continue
            glabel = trim_text('「%s」·%s' % (g.get('title') or '', s.get('text') or ''), 24)
            cands.append({'id': '', 'text': glabel, 'w': 1, 'date': today,
                           'goalId': g.get('id') or '', 'stepIndex': si})
    cands.sort(key=lambda x: (x['w'], x['date']))

    blocks, used, cur = [], set(), from_
    while cur + BLOCK <= to_ and len(blocks) < MAXN:
        hit = None
        for b in busy:
            if cur + BLOCK > b['a'] and cur < b['b']:
                hit = b
        if hit:
            cur = hit['b'] + GAP
            continue
        pick = None
        for x in cands:
            if x['text'] not in used:
                pick = x
                break
        if not pick:
            break
        used.add(pick['text'])
        src = 'mistake' if pick['w'] == -1 else ('overdue' if pick['w'] == 0 else ('goal' if pick['w'] == 1 else 'today'))
        blocks.append({'start': to_hm(cur), 'end': to_hm(cur + BLOCK), 'text': pick['text'],
                       'todo_id': pick['id'] or '',
                       'mistake_ids': pick.get('mkIds') or None,
                       'goalId': pick.get('goalId') or '', 'stepIndex': pick.get('stepIndex'),
                       'source': src})
        cur += BLOCK + GAP
    conflicts = [{'name': b['name'], 'start': to_hm(b['a']), 'end': to_hm(b['b'])}
                 for b in busy if b['b'] > from_ and b['a'] < to_]
    spare = [x['text'] for x in cands if x['text'] not in used]
    return {'ok': True,
            'reason': '' if blocks else ('时间被课和课间占满了' if cands else '今天没有要补的事'),
            'window': {'from': to_hm(from_), 'to': to_hm(to_)},
            'blocks': blocks, 'conflicts': conflicts, 'left': spare[:4]}


# ---------------------------------------------------------------- 服务

# 兼容原有 `from domain_service import ...`：连下划线辅助函数也一并重导出
__all__ = [k for k in list(globals()) if not k.startswith('__') and k != 'annotations']
