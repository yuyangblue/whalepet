# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域业务服务（v183）

把「待办 / 提醒 / 今晚计划」的读取和写入从网页脚本搬到 Python，主窗只负责渲染：

- 读：`snapshot()` 从 `domain.db` 组装学习快照，每条记录带稳定 ID 和 rev，
  每个域带版本号。只有专注计时器那一小段实时态（还剩多少秒、结束后待决定）
  仍由网页提供，走 `window.__liveFocus()` 这个窄接口。
- 写：`apply(op)` 在一个 SQLite 事务里改一条待办，动作 ID 去重，回执落
  `action_receipts`；重启后拿同一个 op_id 重放，回的是第一次那份结果。
- 计划：`plan_draft()` 是 `pure.js` 里 `planEvening` 的逐行移植，同一份输入
  必须得到同一份输出（`v183_plan_parity.py` 用 Python 和网页各算一遍对照）。

域版本的用法：只有这里执行的操作会 `bump` 版本；网页整份存档同步（`save_data`）
不改版本。于是网页带着旧版本号写回时能被认出来并拒绝，旧窗晚写不会盖掉新数据。
"""
from __future__ import annotations

import re
import secrets
import threading
import time
from datetime import date, datetime, timedelta

# 已经由 Python 接管的写入种类
PY_KINDS = ('todo_add', 'todo_update', 'todo_done', 'focus_recall', 'plan_apply',
            'focus_start', 'focus_pause', 'focus_resume', 'focus_end', 'focus_cancel', 'focus_decide',
            'memory_add', 'memory_delete', 'memory_update',
            'todo_delete', 'due_add', 'due_update', 'due_delete',
            'course_add', 'course_update', 'course_delete', 'inbox_ack',
            'mistake_add', 'mistake_delete', 'mistake_review',
            'checkin_add', 'checkin_mark',
            'schedule_add', 'schedule_update', 'schedule_delete',
            'goal_add', 'goal_update',
            'persona_set')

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
        head = '逾期 ' if dd < 0 else ('今天 ' if dd == 0 else ('明天 ' if dd == 1 else ''))
        return head + at[11:16]
    return ''


def new_id(prefix='t'):
    return prefix + format(int(time.time() * 1000), 'x') + secrets.token_hex(2)


def trim_text(s, n=26):
    t = re.sub(r'\s+', ' ', str('' if s is None else s)).strip()
    k = n or 26
    return t[:k] if len(t) > k else t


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
    return bool(re.match(r'^\d{1,2}:\d{2}$', str(s or '').strip()))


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


def persona_norm(value):
    """把库里或老档里的性格设定收敛成四件套；坏值退回默认，不回抛。"""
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
    extra = extra.strip()[:200] if isinstance(extra, str) else PERSONA_DEF['extra']
    return {'nick': nick, 'tone': tone, 'cling': cling, 'extra': extra}


def persona_apply(cur, args):
    """面板四件套：只改传来的字段，空串表示清掉；返回 (新配置, 改动说明)。"""
    p = persona_norm(cur)
    a = args if isinstance(args, dict) else {}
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
        v = str(a.get('extra') or '').strip()[:200]
        if v != p['extra']:
            p['extra'] = v
            changed.append('设定已更新' if v else '设定已清空')
    return p, changed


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


def mem_add_item(items, text, source):
    line = mem_key(str('' if text is None else text)[:200])
    if not line:
        return None
    for it in items:
        if isinstance(it, dict) and it.get('deleted') and mem_key(it.get('text')) == line:
            it['deleted'] = False
    for it in mem_active(items):
        if mem_key(it.get('text')) == line:
            return it
    it = {'id': 'm' + format(int(time.time() * 1000), 'x') + secrets.token_hex(1),
          'text': line, 'kind': 'fact', 'tags': [], 'aliases': [], 'confidence': 0.6,
          'weight': 3, 'createdAt': datetime.now().isoformat(), 'lastUsedAt': None,
          'uses': 0, 'source': source or 'chat', 'expiresAt': None,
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
        blocks.append({'start': to_hm(cur), 'end': to_hm(cur + BLOCK), 'text': pick['text'],
                       'todo_id': pick['id'] or '',
                       'mistake_ids': pick.get('mkIds') or None,
                       'source': 'mistake' if pick['w'] == -1 else ('overdue' if pick['w'] == 0 else 'today')})
        cur += BLOCK + GAP
    conflicts = [{'name': b['name'], 'start': to_hm(b['a']), 'end': to_hm(b['b'])}
                 for b in busy if b['b'] > from_ and b['a'] < to_]
    spare = [x['text'] for x in cands if x['text'] not in used]
    return {'ok': True,
            'reason': '' if blocks else ('时间被课和课间占满了' if cands else '今天没有要补的事'),
            'window': {'from': to_hm(from_), 'to': to_hm(to_)},
            'blocks': blocks, 'conflicts': conflicts, 'left': spare[:4]}


# ---------------------------------------------------------------- 服务
class DomainService:
    """一个存档一个实例；读写都走 DomainStore 的短连接事务。"""

    def __init__(self, store, data_provider=None, mem_writer=None, goal_writer=None):
        self.store = store
        self._data = data_provider or (lambda: {})
        self._lock = threading.RLock()
        # v188：记忆写入要落 memory.md，由 main.py 注入原子写文件的回调
        self._mem_writer = mem_writer
        # v191：目标写入要同步 goals.json 镜像
        self._goal_writer = goal_writer

    # ---------- 读域 ----------
    def _list(self, name):
        try:
            value = self.store.read_domain(name, [])
        except Exception:
            return []
        if not isinstance(value, list):
            return []
        return [dict(x) for x in value if isinstance(x, dict)]

    def _map(self, name):
        try:
            value = self.store.read_domain(name, {})
        except Exception:
            return {}
        return dict(value) if isinstance(value, dict) else {}

    def _data_obj(self):
        try:
            d = self._data()
        except Exception:
            return {}
        return d if isinstance(d, dict) else {}

    def revs(self):
        out = {}
        for name in ('todos', 'dues', 'focus', 'courses', 'checkins', 'checkin_tasks'):
            try:
                out[name] = int(self.store.domain_version(name))
            except Exception:
                out[name] = 0
        return out

    # ---------- 快照 ----------
    def snapshot(self, live=None):
        """给独立窗和 Agent 的学习快照。v197 起计时器实时态也来自已提交的
        focus_live 域，不再问主窗网页（live 参数仅为兼容保留，忽略）。"""
        now = datetime.now()
        tk = ymd(now.date())
        week1 = str(self._data_obj().get('week1') or '')
        week = current_week(week1)
        mon, sun = week_bounds(now.date())
        wmon, wend = ymd(mon), ymd(sun)

        todos = self._list('todos')
        rows = []
        for t in todos:
            rows.append({'id': t.get('id'), 'text': t.get('text') or '',
                         'date': t.get('date') or '', 'at': t.get('at') or '',
                         'done': bool(t.get('done')), 'when': todo_when(t),
                         'mk': len(t.get('mkIds') or []), 'rev': int(t.get('rev') or 0)})

        def is_overdue(t):
            if t.get('done'):
                return False
            d, at = str(t.get('date') or ''), str(t.get('at') or '')
            return bool((d and d < tk) or (at and at[:10] < tk))

        today_ids = [t.get('id') for t in todos
                     if not t.get('done') and (
                         (t.get('date') and str(t.get('date')) <= tk)
                         or (not t.get('date') and not t.get('at'))
                         or (t.get('at') and str(t.get('at'))[:10] <= tk))]
        overdue_ids = [t.get('id') for t in todos if is_overdue(t)]

        dues = []
        for d in self._list('dues'):
            dues.append({'id': d.get('id'), 'name': d.get('name') or d.get('text') or '',
                         'date': d.get('date') or '', 'diff': day_diff(d.get('date'))})
        next_due = None
        for d in sorted([x for x in dues if x['diff'] >= 0], key=lambda x: x['diff']):
            next_due = d
            break

        nx = next_class_info(self._list('courses'), week1, now)
        next_class = None
        if nx:
            when = '今天' if nx['off'] == 0 else ('明天' if nx['off'] == 1 else WD_NAMES[(nx['day'] - 1) % 7])
            c = nx['c']
            next_class = {'name': c.get('name') or '', 'today': nx['off'] == 0,
                          'meta': when + ' ' + str(c.get('start') or '')
                          + ((' · ' + str(c['place'])) if c.get('place') else '')}

        focus_rows = self._list('focus')
        # v197：活跃轮次/刚结束待决定都从 focus_live 域推导，双窗同一份已提交状态
        lr = self._live_round()
        focus_view, ended_view = None, None
        if lr.get('status') in ('running', 'paused'):
            focus_view = self._live_focus_view(lr)
        elif lr.get('status') == 'ended':
            rec_at = int(lr.get('recAt') or lr.get('at') or 0)
            rec = next((r for r in focus_rows if int(r.get('at') or 0) == rec_at), None) or {}
            ended_view = {'id': lr.get('todoId') or '', 'todo': lr.get('todo') or '',
                          'kind': lr.get('kind') or '', 'mins': int(lr.get('min') or 0),
                          'recAt': rec_at, 'recRev': int(rec.get('rev') or 0),
                          'recall': rec.get('recall') or ''}
        today_rounds = [r for r in focus_rows if str(r.get('d') or '') == tk]
        week_rows = [r for r in focus_rows if wmon <= str(r.get('d') or '') <= wend]
        focus_today = {
            'rounds': len(today_rounds),
            'mins': sum(int(r.get('min') or 0) for r in today_rounds),
            'week': sum(int(r.get('min') or 0) for r in week_rows),
        }

        cks = []
        for t in self._list('checkin_tasks'):
            cks.append({'id': t.get('id'), 'name': t.get('name') or '',
                        'done': bool((t.get('days') or {}).get(tk))})
        cks.sort(key=lambda x: 1 if x['done'] else 0)

        courses_today = []
        dow = now.isoweekday()
        for c in self._list('courses'):
            if c.get('tba') or not c.get('start'):
                continue
            if int(c.get('day') or 0) != dow:
                continue
            if not course_active(c, week, tk, week1):
                continue
            courses_today.append({'name': c.get('name') or '', 'start': c.get('start') or '',
                                  'end': c.get('end') or ''})

        return {
            'ok': True,
            'now': {'date': tk, 'hm': pad2(now.hour) + ':' + pad2(now.minute)},
            'todos': rows,
            'today': today_ids,
            'overdue': overdue_ids,
            'dues': dues,
            'next': next_class,
            'due': next_due,
            'focus': focus_view,
            'focusToday': focus_today,
            'weekStart': wmon,
            'weekEnd': wend,
            'weekRounds': [{'d': r.get('d') or '', 'min': int(r.get('min') or 0),
                            'at': r.get('at') or 0, 'todo': r.get('todo') or '',
                            'todoId': r.get('todoId') or '', 'recall': r.get('recall') or ''}
                           for r in week_rows],
            'focusRounds': [{'todo': r.get('todo') or '', 'min': int(r.get('min') or 0),
                             'recall': r.get('recall') or '', 'at': r.get('at') or 0,
                             'rev': int(r.get('rev') or 0)}
                            for r in reversed(today_rounds)],
            'ended': ended_view,
            'cks': cks,
            'coursesToday': courses_today,
            'revs': self.revs(),
            'source': 'python',
        }

    # ---------- 写入 ----------
    def apply(self, op):
        op = op if isinstance(op, dict) else {}
        oid = str(op.get('op_id') or '').strip()
        if not oid:
            return {'ok': False, 'err': '缺少操作 ID'}
        kind = str(op.get('kind') or '')
        if kind not in PY_KINDS:
            return {'ok': False, 'err': '这个操作还没搬到 Python：' + kind, 'code': 'E_NOT_MIGRATED'}
        rid = 'learn:' + oid
        try:
            got = self.store.get_action(rid)
        except Exception:
            got = None
        if got:
            res = dict(got.get('result') or {})
            res['dedup'] = True
            return res
        with self._lock:
            try:
                got = self.store.get_action(rid)
            except Exception:
                got = None
            if got:
                res = dict(got.get('result') or {})
                res['dedup'] = True
                return res
            handler = getattr(self, '_op_' + kind, None)
            if handler is None:
                return {'ok': False, 'err': '这个操作还没接上：' + kind}
            res = handler(op)
            if not res.get('ok'):
                return res
            sync = res.get('sync') or {}
            # v188：记忆写入推多个域，sync 是列表；取最大域版本作回执 rev
            if isinstance(sync, list):
                sync_rev = max([int(s.get('rev') or 0) for s in sync] or [0])
            else:
                sync_rev = int(sync.get('rev') or 0)
            try:
                self.store.save_action({'action_id': rid, 'kind': kind, 'at': time.time(),
                                        'rev': sync_rev,
                                        'result': {k: v for k, v in res.items() if k != 'sync'}})
            except Exception:
                pass
            # 待办等 handler 不带 rev，这里补域版本；focus_recall 自带记录修订号，保留它
            if 'rev' not in res:
                res['rev'] = sync_rev
            return res

    def _save_todos(self, items, action, op_id):
        saved = self.store.replace_domain('todos', items, source='learn_apply',
                                          action=action, note=str(op_id or '')[:40], bump=True)
        return int(saved.get('version') or 0)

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
        if t.get('done'):
            return {'ok': True, 'already': True, 'id': t.get('id'),
                    'summary': '「%s」早就完成了' % (t.get('text') or '')}
        t['done'] = True
        t['doneAt'] = int(time.time() * 1000)
        t['rev'] = int(t.get('rev') or 0) + 1
        if op.get('at'):
            t['focusAt'] = op.get('at')
        rev = self._save_todos(items, 'todo_done', op.get('op_id'))
        return {'ok': True, 'id': t.get('id'), 'summary': '已完成「%s」' % (t.get('text') or ''),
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

    def _op_focus_recall(self, op):
        """port 自 app.js learnApplyLocal 的 focus_recall：改某轮回顾，带 base_rev 守卫。"""
        items = self._list('focus')
        at = op.get('at')
        rec = None
        if at not in (None, ''):
            try:
                atn = int(at)
                rec = next((r for r in items if int(r.get('at') or 0) == atn), None)
            except Exception:
                rec = None
        else:
            tk = today_key()
            today = [r for r in items if str(r.get('d') or '') == tk]
            rec = today[-1] if today else None
        if rec is None:
            return {'ok': False, 'err': '这一轮记录找不到了'}
        cur_rev = int(rec.get('rev') or 0)
        base = op.get('base_rev')
        if base not in (None, ''):
            try:
                if int(base) != cur_rev:
                    return {'ok': False, 'code': 'E_STALE', 'rev': cur_rev,
                            'err': '这轮回顾已在别处改过，先用「用对方的 / 保留我的」确认'}
            except Exception:
                pass
        rec['recall'] = str(op.get('text') or '').strip()[:200]
        rec['rev'] = cur_rev + 1
        saved = self.store.replace_domain('focus', items, source='learn_apply',
                                          action='focus_recall', note=str(op.get('op_id') or '')[:40],
                                          bump=True)
        rev = int(saved.get('version') or 0)
        return {'ok': True, 'at': rec.get('at'), 'rev': rec['rev'],
                'summary': ('回顾记下了：' + rec['recall'][:20]) if rec['recall'] else '回顾清空了',
                'sync': {'domain': 'focus', 'items': items, 'rev': rev,
                         'touched': [], 'kind': 'focus_recall'}}

    # ---------- v197：专注轮次（开始/暂停/继续/结束/取消/三选一） ----------
    # 活跃轮次存 focus_live 域（业务层独占写），结束那一刻才往 focus 域落记录，
    # 统计口径与旧版一致；两个窗口都照已提交状态显示，不再经旧主窗 JS 桥执行。
    def _live_round(self):
        r = self._map('focus_live')
        return r if r.get('at') and r.get('status') else {}

    def _save_live(self, round_obj, action, op_id):
        saved = self.store.replace_domain('focus_live', round_obj or {}, source='learn_apply',
                                          action=action, note=str(op_id or '')[:40], bump=True)
        return int(saved.get('version') or 0)

    def _live_sync(self, round_obj, rev, kind):
        return {'domain': 'focus_live', 'items': round_obj or {}, 'rev': rev,
                'touched': [], 'kind': kind}

    def _live_focus_view(self, r):
        """快照里 focus 字段的形状，与旧 __liveFocus 保持一致。"""
        left = int(r.get('left') or 0)
        if r.get('status') == 'running':
            ms = int(r.get('endsAt') or 0) - int(time.time() * 1000)
            left = max(0, (ms + 999) // 1000)
        return {'todo': r.get('todo') or '', 'id': r.get('todoId') or '',
                'kind': r.get('kind') or '', 'left': left,
                'totalSec': int(r.get('min') or 0) * 60, 'minutes': int(r.get('min') or 0),
                'mode': 'work', 'paused': r.get('status') == 'paused'}

    def _live_at_match(self, live, op):
        at = op.get('at')
        if at in (None, ''):
            return True
        try:
            return int(at) == int(live.get('at') or 0)
        except Exception:
            return False

    def _op_focus_start(self, op):
        live = self._live_round()
        if live.get('status') in ('running', 'paused'):
            return {'ok': False, 'code': 'E_RUNNING', 'err': '已经有一轮在走了',
                    'focus': self._live_focus_view(live)}
        bind_id, bind_text, bind_kind = '', '', ''
        if op.get('ck_id'):
            ck = next((c for c in self._list('checkin_tasks')
                       if str(c.get('id') or '') == str(op.get('ck_id'))), None)
            if ck is None:
                return {'ok': False, 'code': 'E_NOTFOUND', 'err': '这个打卡已经不在了'}
            bind_id, bind_text, bind_kind = str(ck.get('id')), str(ck.get('name') or ''), 'ck'
        elif op.get('id') or op.get('keyword') or op.get('task') or op.get('text'):
            t, fuzzy = self._pick(self._todos(), op)
            if t is None:
                return self._miss(op, fuzzy)
            bind_id, bind_text = str(t.get('id')), str(t.get('text') or '')
        elif not op.get('free'):
            return {'ok': False, 'code': 'E_NOTFOUND', 'err': '这条待办已经不在了'}
        try:
            mins = int(op.get('minutes') or 0)
        except Exception:
            mins = 0
        if mins <= 0:
            mins = 25
        mins = max(1, min(120, mins))
        now_ms = int(time.time() * 1000)
        r = {'at': now_ms, 'min': mins, 'todo': bind_text[:40], 'todoId': bind_id,
             'kind': bind_kind, 'status': 'running', 'endsAt': now_ms + mins * 60000,
             'left': mins * 60, 'decision': ''}
        rev = self._save_live(r, 'focus_start', op.get('op_id'))
        summary = ('开始专注「%s」（%d 分钟）' % (bind_text, mins)) if bind_text \
            else ('开始自由专注（%d 分钟）' % mins)
        return {'ok': True, 'id': bind_id, 'text': bind_text, 'minutes': mins,
                'at': now_ms, 'summary': summary,
                'sync': self._live_sync(r, rev, 'focus_start')}

    def _op_focus_pause(self, op):
        live = self._live_round()
        if not live or live.get('status') != 'running':
            return {'ok': False, 'code': 'E_NO_ROUND', 'err': '现在没有正在走的一轮'}
        if not self._live_at_match(live, op):
            return {'ok': False, 'code': 'E_STALE', 'err': '这一轮已经换过了'}
        ms = int(live.get('endsAt') or 0) - int(time.time() * 1000)
        left = max(0, (ms + 999) // 1000)
        if left <= 0:
            return self._op_focus_end(op)      # 时间其实已经到了，直接收尾
        live.update(status='paused', left=left, endsAt=0)
        rev = self._save_live(live, 'focus_pause', op.get('op_id'))
        return {'ok': True, 'at': live.get('at'), 'left': left, 'summary': '计时暂停了',
                'sync': self._live_sync(live, rev, 'focus_pause')}

    def _op_focus_resume(self, op):
        live = self._live_round()
        if not live or live.get('status') != 'paused':
            return {'ok': False, 'code': 'E_NO_ROUND', 'err': '现在没有暂停着的一轮'}
        if not self._live_at_match(live, op):
            return {'ok': False, 'code': 'E_STALE', 'err': '这一轮已经换过了'}
        left = max(1, int(live.get('left') or 0))
        live.update(status='running', endsAt=int(time.time() * 1000) + left * 1000)
        rev = self._save_live(live, 'focus_resume', op.get('op_id'))
        return {'ok': True, 'at': live.get('at'), 'left': left, 'summary': '继续这一轮',
                'sync': self._live_sync(live, rev, 'focus_resume')}

    def _op_focus_end(self, op):
        live = self._live_round()
        if not live or live.get('status') not in ('running', 'paused'):
            return {'ok': False, 'code': 'E_NO_ROUND', 'err': '这一轮已经不在走了'}
        if not self._live_at_match(live, op):
            return {'ok': False, 'code': 'E_STALE', 'err': '这一轮已经换过了'}
        items = self._list('focus')
        rec = {'d': today_key(), 'min': int(live.get('min') or 0),
               'at': int(live.get('at') or 0), 'recall': ''}
        if live.get('todo'):
            rec['todo'] = str(live['todo'])[:40]
            rec['todoId'] = live.get('todoId') or ''
        items.append(rec)
        cut = ymd((datetime.now() - timedelta(days=365)).date())
        items = [x for x in items if str(x.get('d') or '') >= cut]
        saved = self.store.replace_domain('focus', items, source='learn_apply',
                                          action='focus_end', note=str(op.get('op_id') or '')[:40],
                                          bump=True)
        frev = int(saved.get('version') or 0)
        # 自由专注没有待办可决定，落完记录就收掉活跃轮次（与旧版无结束卡一致）
        if live.get('todo') or live.get('todoId'):
            live.update(status='ended', left=0, endsAt=0, recAt=rec['at'])
            lrev = self._save_live(live, 'focus_end', op.get('op_id'))
            live_payload = live
        else:
            lrev = self._save_live({}, 'focus_end', op.get('op_id'))
            live_payload = {}
        return {'ok': True, 'at': rec['at'], 'rec': rec, 'minutes': rec['min'],
                'summary': '这轮 %d 分钟结束了' % rec['min'],
                'sync': [{'domain': 'focus', 'items': items, 'rev': frev,
                          'touched': [], 'kind': 'focus_end'},
                         self._live_sync(live_payload, lrev, 'focus_end')]}

    def _op_focus_cancel(self, op):
        live = self._live_round()
        if not live:
            return {'ok': True, 'already': True, 'summary': '本来就没有在走的一轮'}
        if not self._live_at_match(live, op):
            return {'ok': False, 'code': 'E_STALE', 'err': '这一轮已经换过了'}
        rev = self._save_live({}, 'focus_cancel', op.get('op_id'))
        return {'ok': True, 'summary': '这一轮放下了',
                'sync': self._live_sync({}, rev, 'focus_cancel')}

    def _op_focus_decide(self, op):
        action = str(op.get('action') or '')
        if action not in ('done', 'again', 'later'):
            return {'ok': False, 'err': '这个决定不认识：' + action}
        live = self._live_round()
        if not live or live.get('status') != 'ended':
            return {'ok': False, 'code': 'E_NO_END', 'err': '现在没有刚结束、等你决定的一轮'}
        at = op.get('at')
        if at not in (None, ''):
            try:
                if int(at) != int(live.get('recAt') or live.get('at') or 0):
                    return {'ok': False, 'code': 'E_STALE', 'err': '这轮已经处理过了'}
            except Exception:
                pass
        syncs = []
        oid = op.get('op_id')
        if action == 'done':
            tid = live.get('todoId')
            if tid and live.get('kind') != 'ck':
                items = self._todos()
                t = next((x for x in items if str(x.get('id') or '') == str(tid)), None)
                if t is not None and not t.get('done'):
                    t['done'] = True
                    t['doneAt'] = int(time.time() * 1000)
                    t['focusAt'] = int(live.get('recAt') or live.get('at') or 0)
                    t['rev'] = int(t.get('rev') or 0) + 1
                    trev = self._save_todos(items, 'focus_done', oid)
                    syncs.append({'domain': 'todos', 'items': items, 'rev': trev,
                                  'touched': [tid], 'kind': 'todo_done'})
            rev = self._save_live({}, 'focus_decide', oid)
            syncs.append(self._live_sync({}, rev, 'focus_decide'))
            summary = ('好，把「%s」划掉了' % live.get('todo')) if live.get('todo') else '这轮完成了'
            return {'ok': True, 'action': action, 'summary': summary, 'sync': syncs}
        if action == 'again':
            now_ms = int(time.time() * 1000)
            mins = max(1, int(live.get('min') or 25))
            nr = {'at': now_ms, 'min': mins, 'todo': live.get('todo') or '',
                  'todoId': live.get('todoId') or '', 'kind': live.get('kind') or '',
                  'status': 'running', 'endsAt': now_ms + mins * 60000,
                  'left': mins * 60, 'decision': ''}
            rev = self._save_live(nr, 'focus_decide', oid)
            summary = ('再来一轮：%s（%d 分钟）' % (live.get('todo'), mins)) if live.get('todo') \
                else ('再来一轮专注（%d 分钟）' % mins)
            return {'ok': True, 'action': action, 'minutes': mins, 'at': now_ms,
                    'summary': summary, 'sync': self._live_sync(nr, rev, 'focus_decide')}
        rev = self._save_live({}, 'focus_decide', oid)
        return {'ok': True, 'action': action, 'summary': '行，先放着，待办还在',
                'sync': self._live_sync({}, rev, 'focus_decide')}

    # ---------- 今晚计划写入 ----------
    def _courses_on_date(self, ds):
        """port 自 app.js coursesOnDate：目标日期那天生效的课（含单次事件）。"""
        d = parse_day(ds)
        if d is None:
            return []
        week1 = str(self._data_obj().get('week1') or '')
        wk = week_of_only_date(ds, week1)
        dow = d.isoweekday()
        out = []
        for c in self._list('courses'):
            if not isinstance(c, dict) or c.get('tba') or not c.get('start'):
                continue
            if int(c.get('day') or 0) != dow:
                continue
            if not course_active(c, wk, ds, week1):
                continue
            out.append({'name': c.get('name') or '', 'start': c.get('start') or '',
                        'end': c.get('end') or ''})
        return out

    def _plan_validate(self, ds, rows):
        """port 自 app.js planValidate（snap=null 分支）：日期/时段/重叠/课程冲突。"""
        if not rows:
            return '至少留一项，或者点取消。'
        if not _DAY_RE.match(ds):
            return '计划的日期不对，重新生成一次。'
        d = parse_day(ds)
        if d is None or ymd(d) != ds:
            return '计划的日期无效，重新生成一次。'
        now = datetime.now()
        now_min = now.hour * 60 + now.minute
        tk = today_key()
        if ds < tk:
            return '计划的日期已经过去了，重新生成一次。'
        is_today = ds == tk
        todo_list = self._todos()
        span = []
        for i, b in enumerate(rows):
            a, z = hm2min(b.get('start')), hm2min(b.get('end'))
            if a < 0 or z < 0:
                return '第 %d 项的时间没填完整。' % (i + 1)
            if z > 1440:
                return '第 %d 项跨过了午夜，拆成两天再排。' % (i + 1)
            if z <= a:
                return '第 %d 项的结束时间要晚于开始；跨午夜请拆成两天。' % (i + 1)
            if not str(b.get('text') or '').strip():
                return '第 %d 项还没写做什么。' % (i + 1)
            tid = b.get('todo_id')
            if tid and not any(t and t.get('id') == tid for t in todo_list):
                return '第 %d 项对应的待办已经不在了，重新生成一次再写。' % (i + 1)
            if is_today and a < now_min:
                return '第 %d 项 %s 已经过去了，改成 %s:%s 之后的时间。' % (
                    i + 1, b.get('start'), pad2(now.hour), pad2(now.minute))
            span.append((a, z, b, i))
        for i in range(len(span)):
            for j in range(i + 1, len(span)):
                if span[i][0] < span[j][1] and span[j][0] < span[i][1]:
                    return '第 %d 项和第 %d 项时间重叠了。' % (span[i][3] + 1, span[j][3] + 1)
        courses = self._courses_on_date(ds)
        for a, z, b, i in span:
            for c in courses:
                ca, cz = hm2min(c.get('start')), hm2min(c.get('end'))
                if ca < 0 or cz <= ca:
                    continue
                if a < cz and ca < z:
                    return '「%s」和 %s %s–%s 冲突了。' % (
                        b.get('text'), c.get('name'), c.get('start'), c.get('end') or '')
        return ''

    def _op_plan_apply(self, op):
        """port 自 app.js TOOL_IMPL.plan_apply：把今晚草案写进待办（事务落库）。"""
        blocks = op.get('blocks')
        blocks = blocks if isinstance(blocks, list) else []
        if not blocks:
            return {'ok': False, 'err': '没有要写的块，先把草案拿出来'}
        raw_date = str(op.get('date') or '')
        if raw_date and not _DAY_RE.match(raw_date):
            return {'ok': False, 'err': '日期不是 YYYY-MM-DD，重新生成一次。'}
        ds = raw_date if _DAY_RE.match(raw_date) else today_key()
        rows = []
        for b in blocks:
            b = dict(b) if isinstance(b, dict) else {}
            if not b.get('end'):
                a = hm2min(b.get('start'))
                if a >= 0:
                    z = a + 45
                    b['end'] = pad2(z // 60) + ':' + pad2(z % 60)
                else:
                    b['end'] = ''
            rows.append(b)
        bad = self._plan_validate(ds, rows)
        if bad:
            return {'ok': False, 'err': bad}
        items = self._todos()
        applied, skipped, forget = [], [], []
        for b in rows:
            s = str(b.get('start') or '').strip()
            m = _SHORT_AT_RE.match(s)
            if not m:
                skipped.append('时间不是 HH:MM')
                continue
            at = ds + 'T' + pad2(int(m.group(1))) + ':' + m.group(2)
            text = str(b.get('text') or '').strip()
            tid = b.get('todo_id')
            hit = next((t for t in items if t.get('id') == tid), None) if tid else None
            if hit is not None:
                hit['date'] = ds
                hit['at'] = at
                hit['done'] = False
                hit['rev'] = int(hit.get('rev') or 0) + 1
                forget.append(hit.get('id'))
                applied.append({'text': hit.get('text'), 'at': at, 'updated': True})
                continue
            if not text:
                skipped.append('空条目')
                continue
            mids = b.get('mistake_ids')
            if isinstance(mids, list) and mids:
                joined = ','.join(str(x) for x in mids)
                if any(t.get('at') == at and isinstance(t.get('mkIds'), list)
                       and ','.join(str(x) for x in t['mkIds']) == joined and not t.get('done')
                       for t in items):
                    applied.append({'text': text, 'at': at, 'existed': True})
                    continue
                items.append({'id': new_id('t'), 'text': text[:120], 'date': ds, 'at': at,
                              'done': False, 'plan': True, 'mkIds': mids[:8], 'rev': 1})
                applied.append({'text': text, 'at': at, 'mistakes': len(mids)})
                continue
            if any(t.get('text') == text and t.get('at') == at and not t.get('done') for t in items):
                applied.append({'text': text, 'at': at, 'existed': True})
                continue
            items.append({'id': new_id('t'), 'text': text[:120], 'date': ds, 'at': at,
                          'done': False, 'plan': True, 'rev': 1})
            applied.append({'text': text, 'at': at})
        if not applied:
            return {'ok': False, 'err': '一条都没写进去：' + ('、'.join(skipped) or '参数不对')}
        rev = self._save_todos(items, 'plan_apply', op.get('op_id'))
        summary = '写进待办 %d 条（%s），到点会提醒' % (len(applied), ds[5:])
        if skipped:
            summary += '；跳过 %d 条' % len(skipped)
        return {'ok': True, 'summary': summary,
                'data': {'date': ds, 'applied': applied, 'skipped': skipped},
                'sync': {'domain': 'todos', 'items': items, 'rev': rev,
                         'touched': forget, 'kind': 'plan_apply'}}

    # ---------- 记忆写入（v188，port 自 app.js memAppend/memDeleteItem/memUpdateItem） ----------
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
        it = mem_add_item(items, text, 'chat')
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

    # ---------- Agent UI 工具（v189 第一批：纯 CRUD） ----------
    def _tool_find(self, items, kw, field='text'):
        """移植 app.js toolFind：先全等唯一命中，再包含唯一命中，否则报多条候选。"""
        k = str(kw or '').strip()
        if not k:
            return {'hit': None, 'many': 0, 'cands': []}
        fld = field or 'text'
        exact = [x for x in items if str(x.get(fld) or '') == k]
        if len(exact) == 1:
            return {'hit': exact[0], 'many': 1, 'cands': []}
        part = [x for x in items if k in str(x.get(fld) or '')]
        if len(part) == 1:
            return {'hit': part[0], 'many': 1, 'cands': []}
        return {'hit': None, 'many': len(part),
                'cands': [str(x.get(fld) or '') for x in part[:4]]}

    def _save_domain(self, name, items, action, op_id):
        saved = self.store.replace_domain(name, items, source='learn_apply',
                                          action=action, note=str(op_id or '')[:40], bump=True)
        return int(saved.get('version') or 0)

    @staticmethod
    def _pad_hm(s):
        p = str(s).split(':')
        return pad2(int(p[0])) + ':' + p[1]

    @staticmethod
    def _weeks(v):
        out = []
        for n in (v if isinstance(v, list) else []):
            try:
                n = int(n)
            except (TypeError, ValueError):
                continue
            if 1 <= n <= 30:
                out.append(n)
        return out

    def _op_todo_delete(self, op):
        items = self._todos()
        r = self._tool_find(items, op.get('keyword'), 'text')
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

    def _op_due_add(self, op):
        name = str(op.get('name') or '').strip()
        date = str(op.get('date') or '').strip()
        if not name or not re.match(r'^\d{4}-\d{2}-\d{2}$', date):
            msg = '名字和日期（YYYY-MM-DD）都得有'
            return {'ok': False, 'err': msg, 'summary': msg}
        items = self._list('dues')
        d = {'id': new_id('d'), 'name': name[:40], 'date': date}
        items.append(d)
        rev = self._save_domain('dues', items, 'due_add', op.get('op_id'))
        summary = '倒数日加好了：%s · %s' % (name, date[5:])
        return {'ok': True, 'summary': summary, 'data': {'id': d['id']},
                'sync': {'domain': 'dues', 'items': items, 'rev': rev, 'kind': 'due_add'}}

    def _op_due_update(self, op):
        items = self._list('dues')
        r = self._tool_find(items, op.get('keyword'), 'name')
        if r['hit'] is None:
            msg = ('有好几个都对得上：' + '、'.join(r['cands'])) if r['many'] else '没这个倒数日'
            return {'ok': False, 'err': msg, 'summary': msg}
        d = r['hit']
        changed = []
        name = str(op.get('name') or '').strip()
        if name and name != d.get('name'):
            d['name'] = name[:40]
            changed.append('名字')
        if re.match(r'^\d{4}-\d{2}-\d{2}$', str(op.get('date') or '')):
            d['date'] = op.get('date')
            changed.append('日期')
        if not changed:
            msg = '要改名字还是改日期？'
            return {'ok': False, 'err': msg, 'summary': msg}
        rev = self._save_domain('dues', items, 'due_update', op.get('op_id'))
        summary = '「%s」改了%s（%s）' % (d.get('name'), '、'.join(changed), str(d.get('date'))[5:])
        return {'ok': True, 'summary': summary,
                'sync': {'domain': 'dues', 'items': items, 'rev': rev, 'kind': 'due_update'}}

    def _op_due_delete(self, op):
        items = self._list('dues')
        r = self._tool_find(items, op.get('keyword'), 'name')
        if r['hit'] is None:
            msg = ('有好几个都对得上：' + '、'.join(r['cands'])) if r['many'] else '没这个倒数日'
            return {'ok': False, 'err': msg, 'summary': msg}
        hit = r['hit']
        items = [d for d in items if d.get('id') != hit.get('id')]
        rev = self._save_domain('dues', items, 'due_delete', op.get('op_id'))
        summary = '删掉了倒数日「%s」' % hit.get('name')
        return {'ok': True, 'summary': summary,
                'sync': {'domain': 'dues', 'items': items, 'rev': rev, 'kind': 'due_delete'}}

    def _op_course_add(self, op):
        name = str(op.get('name') or '').strip()
        if not name:
            msg = '这门课/这件事叫什么？'
            return {'ok': False, 'err': msg, 'summary': msg}
        try:
            day = round(float(op.get('day') or 0))
        except (TypeError, ValueError):
            day = 0
        if not (1 <= day <= 7):
            msg = '周几？1=周一 … 7=周日'
            return {'ok': False, 'err': msg, 'summary': msg}
        start = str(op.get('start') or '').strip()
        if not re.match(r'^\d{1,2}:\d{2}$', start):
            msg = '几点开始？给个 HH:MM'
            return {'ok': False, 'err': msg, 'summary': msg}
        end_raw = str(op.get('end') or '').strip()
        end = self._pad_hm(end_raw) if re.match(r'^\d{1,2}:\d{2}$', end_raw) else ''
        c = {'id': new_id('c'), 'name': name[:40], 'day': day, 'start': self._pad_hm(start),
             'end': end, 'place': str(op.get('place') or '')[:40],
             'weeks': self._weeks(op.get('weeks')), 'from': 'agent'}
        items = self._list('courses')
        items.append(c)
        rev = self._save_domain('courses', items, 'course_add', op.get('op_id'))
        wd = ['', '一', '二', '三', '四', '五', '六', '日'][day]
        summary = '课表加了「%s」周%s %s%s%s' % (
            c['name'], wd, c['start'], ('–' + c['end']) if c['end'] else '',
            (' · ' + c['place']) if c['place'] else '')
        return {'ok': True, 'summary': summary, 'data': {'id': c['id']},
                'sync': {'domain': 'courses', 'items': items, 'rev': rev, 'kind': 'course_add'}}

    def _op_course_update(self, op):
        items = self._list('courses')
        r = self._tool_find(items, op.get('keyword'), 'name')
        if r['hit'] is None:
            msg = ('有好几门都对得上：' + '、'.join(r['cands'])) if r['many'] else '课表里没这门'
            return {'ok': False, 'err': msg, 'summary': msg}
        c = r['hit']
        changed = []
        name = str(op.get('name') or '').strip()
        if name and name != c.get('name'):
            c['name'] = name[:40]
            changed.append('名字')
        try:
            day = round(float(op.get('day') or 0))
        except (TypeError, ValueError):
            day = 0
        if 1 <= day <= 7 and day != c.get('day'):
            c['day'] = day
            changed.append('周几')
        if re.match(r'^\d{1,2}:\d{2}$', str(op.get('start') or '').strip()):
            c['start'] = self._pad_hm(str(op.get('start')).strip())
            c.pop('tba', None)
            changed.append('开始')
        if re.match(r'^\d{1,2}:\d{2}$', str(op.get('end') or '').strip()):
            c['end'] = self._pad_hm(str(op.get('end')).strip())
            changed.append('结束')
        if isinstance(op.get('place'), str) and op.get('place') != c.get('place'):
            c['place'] = op.get('place')[:40]
            changed.append('地点')
        if isinstance(op.get('weeks'), list):
            c['weeks'] = self._weeks(op.get('weeks'))
            changed.append('周次')
        if not changed:
            msg = '要改哪一项？'
            return {'ok': False, 'err': msg, 'summary': msg}
        rev = self._save_domain('courses', items, 'course_update', op.get('op_id'))
        summary = '「%s」改了%s' % (c.get('name'), '、'.join(changed))
        return {'ok': True, 'summary': summary,
                'sync': {'domain': 'courses', 'items': items, 'rev': rev, 'kind': 'course_update'}}

    def _op_course_delete(self, op):
        items = self._list('courses')
        r = self._tool_find(items, op.get('keyword'), 'name')
        if r['hit'] is None:
            msg = ('有好几门都对得上：' + '、'.join(r['cands'])) if r['many'] else '课表里没这门'
            return {'ok': False, 'err': msg, 'summary': msg}
        hit = r['hit']
        items = [c for c in items if c.get('id') != hit.get('id')]
        rev = self._save_domain('courses', items, 'course_delete', op.get('op_id'))
        summary = '把「%s」从课表删了' % hit.get('name')
        return {'ok': True, 'summary': summary,
                'sync': {'domain': 'courses', 'items': items, 'rev': rev, 'kind': 'course_delete'}}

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

    # ---------- Agent UI 工具（v190：错题间隔复习） ----------
    def _op_mistake_add(self, op):
        text = str(op.get('text') or '').strip()
        if not text:
            msg = '得先说清是哪道题'
            return {'ok': False, 'err': msg, 'summary': msg}
        subject = str(op.get('subject') or '').strip()[:12] or '未分类'
        tk = today_key()
        m = {'id': new_id('mk'), 'subject': subject, 'text': text[:200],
             'why': str(op.get('why') or '').strip()[:120], 'stage': 0, 'hits': 0,
             'at': datetime.now().isoformat(timespec='milliseconds'),
             'next': mistake_next(0, tk)}
        items = self._list('mistakes')
        items.append(m)
        rev = self._save_domain('mistakes', items, 'mistake_add', op.get('op_id'))
        summary = '记进错题本了（%s），%s 再来过一遍' % (subject, m['next'][5:])
        return {'ok': True, 'summary': summary, 'data': {'id': m['id'], 'next': m['next']},
                'sync': {'domain': 'mistakes', 'items': items, 'rev': rev, 'kind': 'mistake_add'}}

    def _op_mistake_delete(self, op):
        mid = str(op.get('id') or '')
        items = self._list('mistakes')
        hit = next((m for m in items if m.get('id') == mid), None)
        if hit is None:
            msg = '没找到这道题'
            return {'ok': False, 'err': msg, 'summary': msg}
        items = [m for m in items if m.get('id') != mid]
        rev = self._save_domain('mistakes', items, 'mistake_delete', op.get('op_id'))
        summary = '划掉了「%s」' % str(hit.get('text') or '')[:16]
        return {'ok': True, 'summary': summary,
                'sync': {'domain': 'mistakes', 'items': items, 'rev': rev, 'kind': 'mistake_delete'}}

    def _op_mistake_review(self, op):
        mid = str(op.get('id') or '')
        items = self._list('mistakes')
        m = next((x for x in items if x.get('id') == mid), None)
        if m is None:
            msg = '没找到这道题'
            return {'ok': False, 'err': msg, 'summary': msg}
        r = mistake_review(m, today_key())
        m['stage'] = r['stage']
        m['hits'] = int(m.get('hits') or 0) + 1
        m['lastAt'] = datetime.now().isoformat(timespec='milliseconds')
        if r['done']:
            m['archived'] = True
            m['next'] = ''
        else:
            m['next'] = r['next']
        rev = self._save_domain('mistakes', items, 'mistake_review', op.get('op_id'))
        summary = ('「%s」翻满五遍了，收进记住的' % str(m.get('text') or '')[:10]) if r['done'] \
            else ('过了一遍，%d 天后再来：%s' % (r['gap'], str(m.get('text') or '')[:14]))
        return {'ok': True, 'summary': summary,
                'data': {'stage': m['stage'], 'next': m['next'], 'archived': bool(m.get('archived'))},
                'sync': {'domain': 'mistakes', 'items': items, 'rev': rev, 'kind': 'mistake_review'}}

    # ---------- Agent UI 工具（v191：打卡 / 定时任务 / 目标） ----------
    def _op_checkin_add(self, op):
        name = str(op.get('name') or '').strip()
        if not name:
            msg = '这个打卡任务叫什么？'
            return {'ok': False, 'err': msg, 'summary': msg}
        items = self._list('checkin_tasks')
        if any(str(t.get('name') or '') == name for t in items):
            msg = '已经有「%s」这个打卡了' % name
            return {'ok': False, 'err': msg, 'summary': msg}
        t = {'id': new_id('ck'), 'name': name[:30], 'since': today_key(), 'days': {}}
        items.append(t)
        rev = self._save_domain('checkin_tasks', items, 'checkin_add', op.get('op_id'))
        summary = '加了打卡「%s」，今天就能打' % name
        return {'ok': True, 'summary': summary, 'data': {'id': t['id']},
                'sync': {'domain': 'checkin_tasks', 'items': items, 'rev': rev, 'kind': 'checkin_add'}}

    def _op_checkin_mark(self, op):
        items = self._list('checkin_tasks')
        r = self._tool_find(items, op.get('keyword'), 'name')
        if r['hit'] is None:
            msg = ('有好几个打卡任务像：' + '、'.join(r['cands'])) if r['many'] else '没这个打卡任务'
            return {'ok': False, 'err': msg, 'summary': msg}
        t = r['hit']
        tk = today_key()
        days = t.get('days') if isinstance(t.get('days'), dict) else {}
        if days.get(tk):
            return {'ok': True, 'already': True, 'summary': '「%s」今天已经打过了' % t.get('name'),
                    'data': {'already': True}}
        days[tk] = True
        t['days'] = days
        rev1 = self._save_domain('checkin_tasks', items, 'checkin_mark', op.get('op_id'))
        merged = {}
        for x in items:
            for k, v in (x.get('days') or {}).items():
                if v:
                    merged[k] = True
        rev2 = 0
        try:
            saved = self.store.replace_domain('checkins', merged, source='learn_apply',
                                              action='checkin_mark',
                                              note=str(op.get('op_id') or '')[:40], bump=True)
            rev2 = int(saved.get('version') or 0)
        except Exception:
            pass
        summary = '「%s」今天打上了' % t.get('name')
        return {'ok': True, 'summary': summary, 'data': {'id': t.get('id'), 'day': tk},
                'sync': [{'domain': 'checkin_tasks', 'items': items, 'rev': rev1, 'kind': 'checkin_mark'},
                         {'domain': 'checkins', 'items': merged, 'rev': rev2, 'kind': 'checkin_mark'}]}

    def _op_schedule_add(self, op):
        title = str(op.get('title') or '').strip()
        if not title:
            msg = '这条规则叫什么？'
            return {'ok': False, 'err': msg, 'summary': msg}
        kind = str(op.get('sched_kind') or 'daily')
        if kind not in ('daily', 'weekly', 'once', 'interval'):
            kind = 'daily'
        t = str(op.get('time') or '').strip()
        if kind in ('daily', 'weekly', 'once') and not _hm_ok(t):
            msg = '几点？给个 HH:MM'
            return {'ok': False, 'err': msg, 'summary': msg}
        if kind == 'weekly' and not (isinstance(op.get('days'), list) and op.get('days')):
            msg = '每周几？1 是周一'
            return {'ok': False, 'err': msg, 'summary': msg}
        if kind == 'once' and not re.match(r'^\d{4}-\d{2}-\d{2}$', str(op.get('date') or '')):
            msg = '哪一天？YYYY-MM-DD'
            return {'ok': False, 'err': msg, 'summary': msg}
        rule = sched_norm({'title': title, 'kind': kind, 'time': t, 'date': op.get('date'),
                           'days': op.get('days'), 'every': op.get('every'),
                           'prompt': op.get('prompt'), 'action': 'say', 'from': 'agent'})
        items = self._list('schedules')
        items.append(rule)
        rev = self._save_domain('schedules', items, 'schedule_add', op.get('op_id'))
        summary = '定好了「%s」%s' % (rule['title'], sched_when(rule))
        return {'ok': True, 'summary': summary, 'data': {'id': rule['id'], 'when': sched_when(rule)},
                'sync': {'domain': 'schedules', 'items': items, 'rev': rev, 'kind': 'schedule_add'}}

    def _op_schedule_update(self, op):
        kw = str(op.get('keyword') or '').strip()
        if not kw:
            msg = '改哪一条？给个关键词'
            return {'ok': False, 'err': msg, 'summary': msg}
        items = self._list('schedules')
        hits = [r for r in items if kw in str(r.get('title') or '')]
        if not hits:
            msg = '没有叫「%s」的定时任务' % kw
            return {'ok': False, 'err': msg, 'summary': msg}
        if len(hits) > 1:
            msg = '有好几条都对得上：' + '、'.join(str(r.get('title') or '') for r in hits[:4])
            return {'ok': False, 'err': msg, 'summary': msg}
        r = hits[0]
        changed = []
        title = str(op.get('title') or '').strip()
        if title and title != r.get('title'):
            r['title'] = title[:30]
            changed.append('名字')
        if _hm_ok(op.get('time')):
            r['time'] = _hm_pad(op.get('time'))
            changed.append('时间 ' + r['time'])
        if isinstance(op.get('days'), list):
            r['days'] = [int(n) for n in op.get('days') if 1 <= int(n) <= 7]
            changed.append('星期')
        try:
            ev = float(op.get('every') or 0)
        except (TypeError, ValueError):
            ev = 0
        if ev > 0:
            r['every'] = max(15, int(round(ev)))
            changed.append('间隔')
        if isinstance(op.get('prompt'), str) and op.get('prompt').strip():
            r['prompt'] = op.get('prompt').strip()[:300]
            changed.append('要做的事')
        if isinstance(op.get('enabled'), bool) and bool(r.get('enabled')) != op.get('enabled'):
            r['enabled'] = op.get('enabled')
            changed.append('恢复' if op.get('enabled') else '停用')
        if not changed:
            msg = '要改什么？时间、星期、内容都没给'
            return {'ok': False, 'err': msg, 'summary': msg}
        # 时间类改动要重新给机会，否则今天那把钥匙已经用掉
        for k in ('lastKey', 'retryPending', 'retryKey', 'retryTries', 'retryAt', 'inFlightAt'):
            r.pop(k, None)
        items = [r if x.get('id') == r.get('id') else x for x in items]
        rev = self._save_domain('schedules', items, 'schedule_update', op.get('op_id'))
        summary = '「%s」改了%s' % (r.get('title'), '、'.join(changed))
        return {'ok': True, 'summary': summary, 'data': {'id': r.get('id'), 'when': sched_when(r)},
                'sync': {'domain': 'schedules', 'items': items, 'rev': rev, 'kind': 'schedule_update'}}

    def _op_schedule_delete(self, op):
        kw = str(op.get('keyword') or '').strip()
        if not kw:
            msg = '撤哪一条？给个关键词'
            return {'ok': False, 'err': msg, 'summary': msg}
        items = self._list('schedules')
        hits = [r for r in items if kw in str(r.get('title') or '')]
        if not hits:
            msg = '没有叫「%s」的定时任务' % kw
            return {'ok': False, 'err': msg, 'summary': msg}
        if len(hits) > 1:
            msg = '有好几条都对得上：' + '、'.join(str(r.get('title') or '') for r in hits[:4])
            return {'ok': False, 'err': msg, 'summary': msg}
        hit = hits[0]
        items = [r for r in items if r.get('id') != hit.get('id')]
        rev = self._save_domain('schedules', items, 'schedule_delete', op.get('op_id'))
        summary = '撤掉了「%s」' % hit.get('title')
        return {'ok': True, 'summary': summary,
                'sync': {'domain': 'schedules', 'items': items, 'rev': rev, 'kind': 'schedule_delete'}}

    def _save_goals(self, items, action, op_id):
        rev = self._save_domain('goals', items, action, op_id)
        if callable(self._goal_writer):
            try:
                self._goal_writer(items)
            except Exception:
                pass
        return rev

    def _op_goal_add(self, op):
        title = str(op.get('title') or '').strip()
        if not title:
            msg = '这个目标叫什么？'
            return {'ok': False, 'err': msg, 'summary': msg}
        items = self._list('goals')
        if any(g.get('title') == title and g.get('status') == 'active' for g in items):
            msg = '已经有这个目标了'
            return {'ok': False, 'err': msg, 'summary': msg}
        g = goal_new(title, op.get('why'), op.get('steps'))
        items.append(g)
        rev = self._save_goals(items, 'goal_add', op.get('op_id'))
        summary = '记下了目标「%s」%s' % (
            g['title'], ('，拆成 %d 步' % len(g['steps'])) if g['steps'] else '')
        return {'ok': True, 'summary': summary, 'data': {'id': g['id']},
                'sync': {'domain': 'goals', 'items': items, 'rev': rev, 'kind': 'goal_add'}}

    def _op_goal_update(self, op):
        items = self._list('goals')
        r = goal_find(items, op.get('keyword'))
        if r['hit'] is None:
            msg = ('有几个目标都对得上：' + '、'.join(r['cands'])) if r['many'] else '没找到这个目标'
            return {'ok': False, 'err': msg, 'summary': msg}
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
                return {'ok': False, 'err': msg, 'summary': msg}
            s['done'] = True
            notes.append('「%s」划掉了' % str(s.get('text'))[:20])
            if steps and all(x.get('done') for x in steps):
                g['status'] = 'done'
                notes.append('整个目标完成')
        if op.get('status'):
            g['status'] = str(op.get('status'))
            st = g['status']
            notes.append('标成完成了' if st == 'done' else ('先搁一搁' if st == 'paused' else '继续推进'))
        g['updatedAt'] = int(time.time() * 1000)
        rev = self._save_goals(items, 'goal_update', op.get('op_id'))
        summary = '「%s」%s' % (g.get('title'), ('，'.join(notes) or '更新了'))
        return {'ok': True, 'summary': summary, 'data': {'id': g.get('id'), 'status': g.get('status')},
                'sync': {'domain': 'goals', 'items': items, 'rev': rev, 'kind': 'goal_update'}}

    # ---------- 性格 ----------
    def _persona(self):
        """读性格域；还没迁过就读老档 data.json 里那份，读不出就用默认。"""
        value = None
        try:
            value = self.store.read_domain('persona', None)
        except Exception:
            value = None
        if not isinstance(value, dict) or not value:
            value = self._data_obj().get('persona')
        return persona_norm(value)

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

    # ---------- 今晚草案 ----------
    def plan_draft(self, args=None):
        a = dict(args or {}) if isinstance(args, dict) else {}
        now = datetime.now()
        today = ymd(now.date())
        raw = str(a.get('date') or '')
        is_today = (not raw) or raw == today
        week1 = str(self._data_obj().get('week1') or '')
        week = current_week(week1)
        courses = self._list('courses')
        ctx = {
            'now': {'date': today if is_today else raw, 'dow': now.isoweekday(),
                    'hm': pad2(now.hour) + ':' + pad2(now.minute)},
            'isToday': is_today,
            'date': today if is_today else raw,
            'window': {'from': a.get('from') or '19:30', 'to': a.get('to') or '22:30'},
            'todos': [{'id': t.get('id'), 'text': t.get('text') or '',
                       'date': t.get('date') or '', 'at': t.get('at') or '',
                       'done': bool(t.get('done'))} for t in self._todos()],
            'courses': [{'name': c.get('name') or '', 'day': int(c.get('day') or 0),
                         'start': c.get('start') or '', 'end': c.get('end') or ''}
                        for c in courses
                        if not c.get('tba') and c.get('start')
                        and course_active(c, week, today, week1)],
            'mistakes': [{'id': m.get('id'), 'subject': m.get('subject') or '',
                          'text': m.get('text') or ''}
                         for m in mistake_due(self._list('mistakes'), raw or today)],
        }
        out = plan_evening(ctx)
        out['source'] = 'python'
        return out