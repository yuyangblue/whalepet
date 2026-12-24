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
            'checkin_add', 'checkin_mark', 'checkin_delete', 'checkin_rename',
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

# v201 内核层：写死在代码里，不可改、设置页只读展示。
# 定「她是谁」——认你、不装、不谄媚、说话有分寸；表达层（口癖/称呼/撒娇频率/偏好）
# 才是她自己能改的部分。
PERSONA_CORE = ['认你', '不装', '不谄媚', '说话有分寸']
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
    extra = extra.strip()[:200] if isinstance(extra, str) else PERSONA_DEF['extra']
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
        v = str(a.get('extra') or '').strip()[:200]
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
        # v242：旧版把人格日记放在 memory 域（category=pet_diary），启动时一次性迁到 diary 域
        try:
            self._migrate_legacy_diaries()
        except Exception:
            pass

    def _migrate_legacy_diaries(self):
        items = self._list('memory')
        legacy = [it for it in items if isinstance(it, dict)
                  and (it.get('category') == 'pet_diary' or it.get('diaryKey'))]
        if not legacy:
            return 0
        days = self._map('diary')
        moved = 0
        for it in legacy:
            day = str(it.get('diaryDay') or '')[:10]
            dk = str(it.get('diaryKey') or '')
            if not day and dk.startswith('pet-diary:'):
                day = dk[len('pet-diary:'):len('pet-diary:') + 10]
            if parse_day(day) is None:
                day = today_key()
            if day not in days:
                days[day] = {
                    'id': str(it.get('id') or new_id('diary')),
                    'day': day,
                    'diaryKey': dk or ('pet-diary:' + day),
                    'kind': 'companion',
                    'text': str(it.get('text') or ''),
                    'facts': it.get('facts') if isinstance(it.get('facts'), dict) else {},
                    'at': str(it.get('createdAt') or datetime.now().isoformat()),
                }
            if not it.get('deleted'):
                it['deleted'] = True
                it['deletedAt'] = datetime.now().isoformat()
                moved += 1
        if moved:
            mem_file = mem_norm_text(mem_strip_deleted(self._mem_file(), items))
            self.store.replace_domain('memory', items, source='migrate',
                                      action='diary_separate', bump=True)
            self.store.replace_domain('memory_file', mem_file, source='migrate',
                                      action='diary_separate', bump=True)
            self.store.replace_domain('diary', days, source='migrate',
                                      action='diary_separate', bump=True)
        return moved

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
            entries = self._todo_entries(t)
            rows.append({'id': t.get('id'), 'text': t.get('text') or '',
                         'date': t.get('date') or '', 'at': t.get('at') or '',
                         'done': bool(t.get('done')), 'when': todo_when(t),
                         'mk': len(t.get('mkIds') or []), 'rev': int(t.get('rev') or 0),
                         'entryTotal': len(entries),
                         'entryDone': sum(1 for e in entries if e.get('done')),
                         'entries': [{'id': e.get('id'), 'text': e.get('text') or '',
                                      'done': bool(e.get('done')), 'at': e.get('at') or ''}
                                     for e in entries[-20:]]})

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
                          'recall': rec.get('recall') or '',
                          'result': focus_result_view(rec.get('result')),
                          'planId': lr.get('planId') or rec.get('planId') or ''}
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
                            'sec': int(r.get('sec') or (int(r.get('min') or 0) * 60)),
                            'at': r.get('at') or 0, 'todo': r.get('todo') or '',
                            'todoId': r.get('todoId') or '', 'recall': r.get('recall') or '',
                            'planId': r.get('planId') or '', 'kind': r.get('kind') or ''}
                           for r in week_rows],
            'focusRounds': [{'todo': r.get('todo') or '', 'min': int(r.get('min') or 0),
                             'sec': int(r.get('sec') or (int(r.get('min') or 0) * 60)),
                             'recall': r.get('recall') or '', 'at': r.get('at') or 0,
                             'rev': int(r.get('rev') or 0), 'planId': r.get('planId') or '',
                             'kind': r.get('kind') or '',
                             'result': focus_result_view(r.get('result'))}
                            for r in reversed(today_rounds)],
            'ended': ended_view,
            'cks': cks,
            'sprints': self.sprint_overview(tk),
            'reviewPlans': self.review_plans(tk),
            'coursesToday': courses_today,
            'revs': self.revs(),
            'source': 'python',
        }

    # ---------- 复习计划（v246 学习平台） ----------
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
                return {'ok': False, 'err': '这个操作还没接上：' + kind,
                        'code': 'E_NOT_MIGRATED'}
            try:
                res = handler(op)
            except StoreWriteError as e:
                return {'ok': False, 'code': 'E_STORE', 'err': str(e)[:160],
                        'summary': str(e)[:160]}
            except Exception as e:
                return {'ok': False, 'code': 'E_INTERNAL',
                        'err': ('操作出错：' + str(e))[:160],
                        'summary': ('操作出错：' + str(e))[:160]}
            if not isinstance(res, dict):
                return {'ok': False, 'code': 'E_INTERNAL', 'err': '操作返回结果异常'}
            if not res.get('ok'):
                if not res.get('code'):
                    res['code'] = self._guess_error_code(res)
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

    @staticmethod
    def _guess_error_code(res):
        msg = str((res or {}).get('err') or (res or {}).get('summary') or '')
        if any(k in msg for k in ('没找到', '没有这', '没这', '不在了', '找不到', '没有了')):
            return 'E_NOTFOUND'
        if any(k in msg for k in ('已经有', '已有', '重复', '都对得上')):
            return 'E_CONFLICT'
        if any(k in msg for k in ('写进去', '没落盘', '数据库')):
            return 'E_STORE'
        return 'E_VALIDATION'

    def _saved_rev(self, saved, what='写入'):
        """落盘结果必须 ok；失败抛 StoreWriteError，由 apply 转成失败回执。"""
        if not isinstance(saved, dict) or not saved.get('ok'):
            err = str((saved or {}).get('err') or '数据库拒绝写入')[:100]
            raise StoreWriteError('%s没落盘：%s' % (what, err))
        return int(saved.get('version') or 0)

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
        rev = self._saved_rev(saved, '专注回顾')
        out = {'ok': True, 'at': rec.get('at'), 'rev': rec['rev'],
               'summary': ('回顾记下了：' + rec['recall'][:20]) if rec['recall'] else '回顾清空了',
               'sync': {'domain': 'focus', 'items': items, 'rev': rev,
                        'touched': [], 'kind': 'focus_recall'}}
        # 关联学习计划的专注：同步更新计划记录里的那条反馈
        if rec.get('planId') and op.get('sync_plan', True):
            pitems = self._list('review_plans')
            plan = next((p for p in pitems if isinstance(p, dict)
                         and str(p.get('id') or '') == str(rec.get('planId'))), None)
            if plan is not None:
                recs = plan.get('records') if isinstance(plan.get('records'), list) else []
                for e in recs:
                    if isinstance(e, dict) and e.get('type') == 'focus' \
                            and int(e.get('atMs') or 0) == int(rec.get('at') or 0):
                        m = int(rec.get('min') or 0)
                        sec = int(rec.get('sec') or (m * 60))
                        e['text'] = rec['recall'] or ((('专注 %d 分钟' % m) if m else ('专注 %d 秒' % sec)))
                plan['records'] = recs[-120:]
                prev = self._save_domain('review_plans', pitems, 'focus_recall', op.get('op_id'))
                out['plan_sync'] = {'domain': 'review_plans', 'items': pitems, 'rev': prev,
                                    'touched': [plan.get('id')], 'kind': 'focus_recall'}
        return out

    def _op_focus_result_save(self, op):
        """v264：记录/修改/清空某轮专注的成果（文字 + 图片均可选）。"""
        focus_items = self._list('focus')
        live = self._live_round()
        live_active = bool(live and live.get('status') in ('running', 'paused'))
        at_raw = op.get('at')
        rec, at = None, None
        if at_raw not in (None, ''):
            try:
                at = int(at_raw)
            except Exception:
                return {'ok': False, 'err': '这轮专注的时间不对'}
            rec = next((r for r in focus_items
                        if int(r.get('at') or 0) == at), None)
            live_at = int(live.get('at') or 0) if live else 0
            if rec is None and not (live and live_at == at
                                    and live.get('status') in ('running', 'paused', 'ended')):
                return {'ok': False, 'code': 'E_NOTFOUND',
                        'err': '这一轮专注已找不到，没法记录成果'}
        else:
            if live_active:
                at = int(live.get('at') or 0)
            else:
                tk = today_key()
                todays = [r for r in focus_items if str(r.get('d') or '') == tk]
                if todays:
                    rec = todays[-1]
                    at = int(rec.get('at') or 0)
                else:
                    return {'ok': False, 'code': 'E_NOTFOUND',
                            'err': '还没有可记录成果的专注轮次'}
        cleaned = clean_focus_result({'text': op.get('text'),
                                      'images': op.get('images') or []})
        if cleaned:
            cleaned['updatedAt'] = datetime.now().isoformat(timespec='seconds')
        view = focus_result_view(cleaned)
        syncs = []
        did = False
        if rec is not None:
            if cleaned:
                rec['result'] = dict(cleaned)
            else:
                rec.pop('result', None)
            rec['rev'] = int(rec.get('rev') or 0) + 1
            saved = self.store.replace_domain('focus', focus_items, source='learn_apply',
                                              action='focus_result_save',
                                              note=str(op.get('op_id') or '')[:40], bump=True)
            rev = self._saved_rev(saved, '专注成果')
            syncs.append({'domain': 'focus', 'items': focus_items, 'rev': rev,
                          'touched': [], 'kind': 'focus_result_save'})
            did = True
            pid = str(rec.get('planId') or '')
            if pid:
                pitems = self._list('review_plans')
                plan = next((p for p in pitems if isinstance(p, dict)
                             and str(p.get('id') or '') == pid), None)
                if plan is not None:
                    recs = plan.get('records') if isinstance(plan.get('records'), list) else []
                    changed = False
                    for e in recs:
                        if isinstance(e, dict) and e.get('type') == 'focus' \
                                and int(e.get('atMs') or 0) == int(rec.get('at') or 0):
                            if cleaned:
                                e['result'] = dict(cleaned)
                            else:
                                e.pop('result', None)
                            changed = True
                    if changed:
                        plan['records'] = recs[-120:]
                        prev = self._save_domain('review_plans', pitems,
                                                 'focus_result_save', op.get('op_id'))
                        syncs.append({'domain': 'review_plans', 'items': pitems, 'rev': prev,
                                      'touched': [plan.get('id')], 'kind': 'focus_result_save'})
        if live and int(live.get('at') or 0) == at \
                and live.get('status') in ('running', 'paused', 'ended'):
            if cleaned:
                live['result'] = dict(cleaned)
            else:
                live.pop('result', None)
            lrev = self._save_live(live, 'focus_result_save', op.get('op_id'))
            syncs.append(self._live_sync(live, lrev, 'focus_result_save'))
            did = True
        if not did:
            return {'ok': False, 'code': 'E_NOTFOUND',
                    'err': '这一轮专注已找不到，没法记录成果'}
        if cleaned:
            if view.get('text'):
                summary = '已记录本轮成果：' + trim_text(view['text'], 20)
            else:
                summary = '已记录本轮成果（%d 张图片）' % len(view.get('images') or [])
        else:
            summary = '本轮成果留空，专注记录没加内容'
        return {'ok': True, 'at': at, 'result': view, 'summary': summary, 'sync': syncs}

    # ---------- v197：专注轮次（开始/暂停/继续/结束/取消/三选一） ----------
    # 活跃轮次存 focus_live 域（业务层独占写），结束那一刻才往 focus 域落记录，
    # 统计口径与旧版一致；两个窗口都照已提交状态显示，不再经旧主窗 JS 桥执行。
    def _live_round(self):
        r = self._map('focus_live')
        return r if r.get('at') and r.get('status') else {}

    def _save_live(self, round_obj, action, op_id):
        saved = self.store.replace_domain('focus_live', round_obj or {}, source='learn_apply',
                                          action=action, note=str(op_id or '')[:40], bump=True)
        return self._saved_rev(saved, '专注计时')

    def _live_sync(self, round_obj, rev, kind):
        return {'domain': 'focus_live', 'items': round_obj or {}, 'rev': rev,
                'touched': [], 'kind': kind}

    def _live_focus_view(self, r):
        """快照里 focus 字段的形状，与旧 __liveFocus 保持一致。

        正计时（countup）轮次没有终点：下发给前端累计毫秒 elapsedMs 与快照时刻
        syncedAt，前端按下标不断往上加；暂停时 elapsedMs 冻结。
        """
        now_ms = int(time.time() * 1000)
        if r.get('countup') or r.get('mode') == 'countup':
            elapsed = max(0, int(r.get('elapsedMs') or 0))
            if r.get('status') == 'running':
                elapsed += max(0, now_ms - int(r.get('startedAt') or now_ms))
            return {'todo': r.get('todo') or '', 'id': r.get('todoId') or '',
                    'kind': r.get('kind') or '', 'left': 0,
                    'totalSec': 0, 'minutes': 0,
                    'elapsedMs': elapsed, 'elapsedSec': elapsed // 1000,
                    'syncedAt': now_ms, 'countup': True, 'mode': 'countup',
                    'paused': r.get('status') == 'paused',
                    'planId': r.get('planId') or '',
                    'status': r.get('status') or '',
                    'endsAt': 0, 'startedAt': int(r.get('startedAt') or 0),
                    'at': int(r.get('at') or 0),
                    'result': focus_result_view(r.get('result'))}
        left = int(r.get('left') or 0)
        if r.get('status') == 'running':
            ms = int(r.get('endsAt') or 0) - now_ms
            left = max(0, (ms + 999) // 1000)
        return {'todo': r.get('todo') or '', 'id': r.get('todoId') or '',
                'kind': r.get('kind') or '', 'left': left,
                'totalSec': int(r.get('min') or 0) * 60, 'minutes': int(r.get('min') or 0),
                'mode': 'work', 'countup': False, 'paused': r.get('status') == 'paused',
                'planId': r.get('planId') or '',
                'status': r.get('status') or '',
                'endsAt': int(r.get('endsAt') or 0), 'syncedAt': now_ms,
                'at': int(r.get('at') or 0),
                'result': focus_result_view(r.get('result'))}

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
        bind_id, bind_text, bind_kind, bind_plan = '', '', '', ''
        free_raw = op.get('free')
        is_free = (free_raw is True or str(free_raw).strip().lower() in ('1', 'true', 'yes', 'on')) \
            if free_raw is not None else False
        plan_id = str(op.get('plan_id') or op.get('planId') or op.get('review_id') or '').strip()
        ck_id = str(op.get('ck_id') or op.get('checkin_id') or '').strip()
        ck_kw = str(op.get('ck_keyword') or op.get('checkin_keyword') or '').strip()
        if ck_id or ck_kw:
            cks = [c for c in self._list('checkin_tasks') if isinstance(c, dict)]
            ck = None
            if ck_id:
                ck = next((c for c in cks if str(c.get('id') or '') == ck_id), None)
            elif ck_kw:
                exact = [c for c in cks if str(c.get('name') or '') == ck_kw]
                part = [c for c in cks if ck_kw in str(c.get('name') or '')]
                if len(exact) == 1:
                    ck = exact[0]
                elif len(exact) > 1 or len(part) > 1:
                    return {'ok': False, 'code': 'E_CONFLICT',
                            'err': '有好几个打卡都像「%s」，先说是哪一个' % ck_kw[:20]}
                elif len(part) == 1:
                    ck = part[0]
            if ck is None:
                return {'ok': False, 'code': 'E_NOTFOUND', 'err': '这个打卡已经不在了'}
            bind_id, bind_text, bind_kind = str(ck.get('id')), str(ck.get('name') or ''), 'ck'
        elif not is_free and plan_id:
            plan = next((p for p in self._list('review_plans') if isinstance(p, dict)
                         and str(p.get('id') or '') == plan_id), None)
            if plan is None:
                return {'ok': False, 'code': 'E_NOTFOUND', 'err': '这条学习计划已经不在了'}
            label = ' · '.join(x for x in (str(plan.get('subject') or '').strip(),
                                            str(plan.get('chapter') or '').strip()) if x) or '学习计划'
            bind_id, bind_text, bind_kind, bind_plan = plan_id, label, 'plan', plan_id
        elif not is_free and (op.get('id') or op.get('keyword') or op.get('task') or op.get('text')):
            t, fuzzy = self._pick(self._todos(), op)
            if t is None:
                return self._miss(op, fuzzy)
            bind_id, bind_text = str(t.get('id')), str(t.get('text') or '')
        elif not is_free:
            return {'ok': False, 'code': 'E_NOTFOUND', 'err': '这条待办已经不在了'}
        try:
            mins = int(op.get('minutes') or 0)
        except Exception:
            mins = 0
        raw_cu = op.get('countup', op.get('count_up'))
        is_countup = raw_cu is True \
            or str(raw_cu).strip().lower() in ('1', 'true', 'yes', 'on') \
            or str(op.get('mode') or '').strip().lower() in ('countup', 'count_up', 'stopwatch')
        now_ms = int(time.time() * 1000)
        if is_countup:
            r = {'at': now_ms, 'min': 0, 'mode': 'countup', 'countup': True,
                 'elapsedMs': 0, 'startedAt': now_ms, 'todo': bind_text[:40],
                 'todoId': bind_id, 'kind': bind_kind, 'planId': bind_plan,
                 'status': 'running', 'endsAt': 0, 'left': 0, 'decision': ''}
            rev = self._save_live(r, 'focus_start', op.get('op_id'))
            summary = (('开始打卡专注「%s」（正计时）' if bind_kind == 'ck' else '开始专注「%s」（正计时）') % bind_text) if bind_text \
                else '开始自由专注（正计时）'
            return {'ok': True, 'id': bind_id, 'text': bind_text, 'minutes': 0,
                    'countup': True, 'mode': 'countup', 'elapsedMs': 0,
                    'startedAt': now_ms, 'at': now_ms, 'planId': bind_plan,
                    'kind': bind_kind, 'summary': summary,
                    'sync': self._live_sync(r, rev, 'focus_start')}
        if mins <= 0:
            mins = 25
        mins = max(1, min(120, mins))
        r = {'at': now_ms, 'min': mins, 'todo': bind_text[:40], 'todoId': bind_id,
             'kind': bind_kind, 'planId': bind_plan,
             'status': 'running', 'endsAt': now_ms + mins * 60000,
             'left': mins * 60, 'decision': ''}
        rev = self._save_live(r, 'focus_start', op.get('op_id'))
        summary = ((('开始打卡专注「%s」（%d 分钟）' if bind_kind == 'ck' else '开始专注「%s」（%d 分钟）') % (bind_text, mins))
                   if bind_text else ('开始自由专注（%d 分钟）' % mins))
        return {'ok': True, 'id': bind_id, 'text': bind_text, 'minutes': mins,
                'at': now_ms, 'planId': bind_plan, 'kind': bind_kind,
                'summary': summary, 'sync': self._live_sync(r, rev, 'focus_start')}

    def _op_focus_pause(self, op):
        live = self._live_round()
        if not live or live.get('status') != 'running':
            return {'ok': False, 'code': 'E_NO_ROUND', 'err': '现在没有正在走的一轮'}
        if not self._live_at_match(live, op):
            return {'ok': False, 'code': 'E_STALE', 'err': '这一轮已经换过了'}
        now_ms = int(time.time() * 1000)
        if live.get('countup') or live.get('mode') == 'countup':
            elapsed = max(0, int(live.get('elapsedMs') or 0)) \
                + max(0, now_ms - int(live.get('startedAt') or now_ms))
            live.update(status='paused', elapsedMs=elapsed, startedAt=0,
                        left=0, endsAt=0)
            rev = self._save_live(live, 'focus_pause', op.get('op_id'))
            return {'ok': True, 'at': live.get('at'), 'left': 0,
                    'elapsedMs': elapsed, 'seconds': elapsed // 1000,
                    'countup': True, 'summary': '计时暂停了',
                    'sync': self._live_sync(live, rev, 'focus_pause')}
        ms = int(live.get('endsAt') or 0) - now_ms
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
        now_ms = int(time.time() * 1000)
        if live.get('countup') or live.get('mode') == 'countup':
            live.update(status='running', startedAt=now_ms, endsAt=0, left=0)
            rev = self._save_live(live, 'focus_resume', op.get('op_id'))
            elapsed = max(0, int(live.get('elapsedMs') or 0))
            return {'ok': True, 'at': live.get('at'), 'left': 0,
                    'elapsedMs': elapsed, 'seconds': elapsed // 1000,
                    'countup': True, 'summary': '继续这一轮',
                    'sync': self._live_sync(live, rev, 'focus_resume')}
        left = max(1, int(live.get('left') or 0))
        live.update(status='running', endsAt=now_ms + left * 1000)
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
        feedback = str(op.get('feedback') or op.get('recall') or op.get('text') or '').strip()[:200]
        now_ms = int(time.time() * 1000)
        if live.get('countup') or live.get('mode') == 'countup':
            if live.get('status') == 'paused':
                elapsed_ms = max(0, int(live.get('elapsedMs') or 0))
            else:
                elapsed_ms = max(0, int(live.get('elapsedMs') or 0)) \
                    + max(0, now_ms - int(live.get('startedAt') or now_ms))
            elapsed_sec = elapsed_ms // 1000
        else:
            total_sec = max(0, int(live.get('min') or 0) * 60)
            total_ms = total_sec * 1000
            if live.get('status') == 'paused':
                left_sec = max(0, min(total_sec, int(live.get('left') or 0)))
                elapsed_ms = (total_sec - left_sec) * 1000
            else:
                rem_ms = int(live.get('endsAt') or 0) - now_ms
                elapsed_ms = max(0, min(total_ms, total_ms - max(0, rem_ms)))
            elapsed_sec = max(0, min(total_sec, int((elapsed_ms + 500) // 1000)))
        rec = {'d': today_key(), 'min': int(elapsed_sec // 60), 'sec': int(elapsed_sec),
               'at': int(live.get('at') or 0), 'recall': feedback}
        live_result = clean_focus_result(live.get('result'))
        if live_result:
            rec['result'] = dict(live_result)
        if live.get('todo'):
            rec['todo'] = str(live['todo'])[:40]
            rec['todoId'] = live.get('todoId') or ''
        if live.get('planId'):
            rec['planId'] = live.get('planId') or ''
            rec['kind'] = 'plan'
        elif live.get('kind'):
            rec['kind'] = live.get('kind') or ''
        items.append(rec)
        cut = ymd((datetime.now() - timedelta(days=365)).date())
        items = [x for x in items if str(x.get('d') or '') >= cut]
        saved = self.store.replace_domain('focus', items, source='learn_apply',
                                          action='focus_end', note=str(op.get('op_id') or '')[:40],
                                          bump=True)
        frev = self._saved_rev(saved, '专注记录')
        syncs = [{'domain': 'focus', 'items': items, 'rev': frev,
                  'touched': [], 'kind': 'focus_end'}]
        # 关联学习计划的专注：把这一轮与反馈记到计划记录里（计划详情能看到）
        if live.get('planId'):
            pitems = self._list('review_plans')
            plan = next((p for p in pitems if isinstance(p, dict)
                         and str(p.get('id') or '') == str(live.get('planId'))), None)
            if plan is not None:
                recs = plan.get('records') if isinstance(plan.get('records'), list) else []
                entry = {'at': datetime.now().isoformat(timespec='seconds'),
                         'type': 'focus', 'min': int(rec.get('min') or 0),
                         'sec': int(elapsed_sec), 'atMs': rec['at'],
                         'text': feedback or ((('专注 %d 分钟' % rec['min']) if rec['min']
                                                else ('专注 %d 秒' % elapsed_sec)))}
                if live_result:
                    entry['result'] = dict(live_result)
                recs.append(entry)
                plan['records'] = recs[-120:]
                prev = self._save_domain('review_plans', pitems, 'focus_end', op.get('op_id'))
                syncs.append({'domain': 'review_plans', 'items': pitems, 'rev': prev,
                              'touched': [plan.get('id')], 'kind': 'focus_end'})
        # 自由专注没有待办可决定，落完记录就收掉活跃轮次（与旧版无结束卡一致）
        if live.get('todo') or live.get('todoId'):
            live.update(status='ended', left=0, endsAt=0, recAt=rec['at'],
                        min=int(rec.get('min') or 0), sec=int(rec.get('sec') or elapsed_sec))
            lrev = self._save_live(live, 'focus_end', op.get('op_id'))
            live_payload = live
        else:
            lrev = self._save_live({}, 'focus_end', op.get('op_id'))
            live_payload = {}
        syncs.append(self._live_sync(live_payload, lrev, 'focus_end'))
        dur = ('%d 分钟' % rec['min']) if rec['min'] else ('%d 秒' % elapsed_sec)
        return {'ok': True, 'at': rec['at'], 'rec': rec, 'minutes': rec['min'],
                'seconds': elapsed_sec, 'planId': rec.get('planId') or '',
                'summary': '这轮专注结束了（%s）%s' % (
                    dur, ('，反馈已记下：' + feedback[:24]) if feedback else ''),
                'sync': syncs}

    def _op_focus_cancel(self, op):
        live = self._live_round()
        if not live:
            return {'ok': True, 'already': True, 'summary': '本来就没有在走的一轮'}
        if not self._live_at_match(live, op):
            return {'ok': False, 'code': 'E_STALE', 'err': '这一轮已经换过了'}
        rev = self._save_live({}, 'focus_cancel', op.get('op_id'))
        return {'ok': True, 'summary': '这一轮放下了',
                'sync': self._live_sync({}, rev, 'focus_cancel')}

    def _mark_checkin_for_focus(self, cid, op_id):
        """打卡专注结束选「完成」时顺带打今天的卡；已打过不重复写。返回 (syncs, msg)。"""
        items = self._list('checkin_tasks')
        t = next((x for x in items if str(x.get('id') or '') == str(cid)), None)
        if t is None:
            return [], ''
        tk = today_key()
        days = t.get('days') if isinstance(t.get('days'), dict) else {}
        if days.get(tk):
            return [], '打卡「%s」今天已经打过了' % str(t.get('name') or '')
        days[tk] = True
        t['days'] = days
        rev1 = self._save_domain('checkin_tasks', items, 'focus_checkin_done', op_id)
        merged = {}
        for x in items:
            for k, v in (x.get('days') or {}).items():
                if v:
                    merged[k] = True
        saved = self.store.replace_domain('checkins', merged, source='learn_apply',
                                          action='focus_checkin_done',
                                          note=str(op_id or '')[:40], bump=True)
        rev2 = self._saved_rev(saved, '打卡汇总')
        return [{'domain': 'checkin_tasks', 'items': items, 'rev': rev1,
                 'touched': [t.get('id')], 'kind': 'focus_checkin_done'},
                {'domain': 'checkins', 'items': merged, 'rev': rev2,
                 'kind': 'focus_checkin_done'}], '打卡「%s」也打上了' % str(t.get('name') or '')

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
            if tid and live.get('kind') == 'plan':
                pitems = self._list('review_plans')
                plan = next((p for p in pitems if isinstance(p, dict)
                             and str(p.get('id') or '') == str(tid)), None)
                if plan is not None and not plan.get('done'):
                    plan['done'] = True
                    plan['doneAt'] = datetime.now().isoformat(timespec='milliseconds')
                    prev = self._save_domain('review_plans', pitems, 'focus_done', oid)
                    syncs.append({'domain': 'review_plans', 'items': pitems, 'rev': prev,
                                  'touched': [tid], 'kind': 'review_done'})
            elif tid and live.get('kind') != 'ck':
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
            elif tid and live.get('kind') == 'ck':
                ck_syncs, ck_msg = self._mark_checkin_for_focus(tid, oid)
                syncs.extend(ck_syncs)
            rev = self._save_live({}, 'focus_decide', oid)
            syncs.append(self._live_sync({}, rev, 'focus_decide'))
            if live.get('kind') == 'ck':
                summary = ('专注结束，' + ck_msg) if ck_msg else '这轮专注完成了'
            elif live.get('todo'):
                summary = '好，把「%s」划掉了' % live.get('todo')
            else:
                summary = '这轮完成了'
            return {'ok': True, 'action': action, 'summary': summary, 'sync': syncs}
        if action == 'again':
            now_ms = int(time.time() * 1000)
            if live.get('countup') or live.get('mode') == 'countup':
                nr = {'at': now_ms, 'min': 0, 'mode': 'countup', 'countup': True,
                      'elapsedMs': 0, 'startedAt': now_ms, 'todo': live.get('todo') or '',
                      'todoId': live.get('todoId') or '', 'kind': live.get('kind') or '',
                      'planId': live.get('planId') or '',
                      'status': 'running', 'endsAt': 0, 'left': 0, 'decision': ''}
                rev = self._save_live(nr, 'focus_decide', oid)
                summary = ('再来一轮正计时：%s' % live.get('todo')) if live.get('todo') \
                    else '再来一轮正计时'
                return {'ok': True, 'action': action, 'minutes': 0, 'countup': True,
                        'at': now_ms, 'summary': summary,
                        'sync': self._live_sync(nr, rev, 'focus_decide')}
            mins = max(1, int(live.get('min') or 25))
            nr = {'at': now_ms, 'min': mins, 'todo': live.get('todo') or '',
                  'todoId': live.get('todoId') or '', 'kind': live.get('kind') or '',
                  'planId': live.get('planId') or '',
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

    def _class_minutes_on_date(self, ds):
        """当天实际上课分钟：把命中课程的 [start,end] 时段做并集合并。

        同一时段可能因调课/合班/多周次边界存在多条记录，直接相加会重复计；
        合并重叠区间后再求和。用户口径是“上课 + 自述自习 + 专注直接相加”，
        这里只负责课表内部不被重复行双算。
        """
        spans = []
        for c in self._courses_on_date(ds):
            a, z = hm2min(c.get('start')), hm2min(c.get('end'))
            if a < 0 or z <= a:
                continue
            spans.append((a, z))
        if not spans:
            return 0
        spans.sort()
        total = 0
        ca, cz = spans[0]
        for a, z in spans[1:]:
            if a <= cz:
                if z > cz:
                    cz = z
            else:
                total += cz - ca
                ca, cz = a, z
        total += cz - ca
        return total

    def _focus_rows_between(self, k0, k1):
        out = []
        for r in self._list('focus'):
            if not isinstance(r, dict):
                continue
            d = str(r.get('d') or r.get('day') or '')[:10]
            if k0 <= d <= k1:
                out.append(r)
        return out

    @staticmethod
    def _focus_min(r):
        try:
            return max(0, int(round(float(r.get('min') if r.get('min') is not None
                                         else r.get('minutes')) or 0)))
        except (TypeError, ValueError):
            return 0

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
                              'done': False, 'plan': True, 'mkIds': mids[:8],
                              'goalId': b.get('goalId') or '', 'stepIndex': b.get('stepIndex'),
                              'rev': 1})
                applied.append({'text': text, 'at': at, 'mistakes': len(mids)})
                continue
            if any(t.get('text') == text and t.get('at') == at and not t.get('done') for t in items):
                applied.append({'text': text, 'at': at, 'existed': True})
                continue
            items.append({'id': new_id('t'), 'text': text[:120], 'date': ds, 'at': at,
                          'done': False, 'plan': True,
                          'goalId': b.get('goalId') or '', 'stepIndex': b.get('stepIndex'),
                          'rev': 1})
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

    # ---------- Agent UI 工具（v189 第一批：纯 CRUD） ----------
    def _tool_find(self, items, kw, field='text', target_id=None):
        """移植 app.js toolFind：ID 精确命中优先，再全等/包含唯一命中，否则报多条候选。"""
        tid = str(target_id or '').strip()
        if tid:
            by_id = next((x for x in items if isinstance(x, dict) and str(x.get('id') or '') == tid), None)
            if by_id is not None:
                return {'hit': by_id, 'many': 1, 'cands': []}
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
        return self._saved_rev(saved, '数据')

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
        return sorted(set(out))

    @staticmethod
    def _weeks_label(ws):
        ws = sorted(set(int(x) for x in (ws or []) if isinstance(x, int) or str(x).isdigit()))
        ws = [x for x in ws if 1 <= x <= 30]
        if not ws:
            return ''
        parts, start, prev = [], ws[0], ws[0]
        for n in ws[1:] + [None]:
            if n is not None and n == prev + 1:
                prev = n
                continue
            parts.append(str(start) if start == prev else '%d-%d' % (start, prev))
            if n is not None:
                start = prev = n
        return ','.join(parts) + '周'

    @classmethod
    def _course_weeks_from_op(cls, op, prev_weeks=None, prev_raw=''):
        """支持 weeks 数组，也支持 rawWeek / weekText 中文周次文本。"""
        has_weeks = isinstance(op.get('weeks'), list)
        raw = str(op.get('rawWeek') or op.get('weekText') or op.get('weeksText') or '').strip()[:40]
        if has_weeks:
            weeks = cls._weeks(op.get('weeks'))
        elif raw:
            weeks = []
            try:
                from schedule_import import parse_weeks
                weeks = cls._weeks(parse_weeks(raw) or [])
            except Exception:
                weeks = []
        else:
            weeks = cls._weeks(prev_weeks or [])
        if raw:
            raw_out = raw
        elif has_weeks:
            raw_out = cls._weeks_label(weeks) or '每周'
        else:
            raw_out = str(prev_raw or '')
        return weeks, raw_out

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
        weeks, raw_week = self._course_weeks_from_op(op)
        c = {'id': new_id('c'), 'name': name[:40], 'day': day, 'start': self._pad_hm(start),
             'end': end, 'place': str(op.get('place') or '')[:40],
             'weeks': weeks, 'rawWeek': raw_week, 'from': 'agent'}
        items = self._list('courses')
        items.append(c)
        rev = self._save_domain('courses', items, 'course_add', op.get('op_id'))
        wd = ['', '一', '二', '三', '四', '五', '六', '日'][day]
        summary = '课表加了「%s」周%s %s%s%s%s' % (
            c['name'], wd, c['start'], ('–' + c['end']) if c['end'] else '',
            (' · ' + c['place']) if c['place'] else '',
            (' · ' + raw_week) if raw_week and raw_week != '每周' else '')
        return {'ok': True, 'summary': summary, 'data': {'id': c['id']},
                'sync': {'domain': 'courses', 'items': items, 'rev': rev, 'kind': 'course_add'}}

    def _op_course_update(self, op):
        items = self._list('courses')
        r = self._tool_find(items, op.get('keyword'), 'name', op.get('id'))
        if r['hit'] is None:
            msg = ('有好几门都对得上：' + '、'.join(r['cands'])) if r['many'] else '课表里没这门'
            return {'ok': False, 'err': msg, 'summary': msg,
                    'code': 'E_CONFLICT' if r['many'] else 'E_NOTFOUND'}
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
        if isinstance(op.get('weeks'), list) or any(
                str(op.get(k) or '').strip() for k in ('rawWeek', 'weekText', 'weeksText')):
            c['weeks'], c['rawWeek'] = self._course_weeks_from_op(
                op, c.get('weeks') or [], c.get('rawWeek') or '')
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
        r = self._tool_find(items, op.get('keyword'), 'name', op.get('id'))
        if r['hit'] is None:
            msg = ('有好几门都对得上：' + '、'.join(r['cands'])) if r['many'] else '课表里没这门'
            return {'ok': False, 'err': msg, 'summary': msg,
                    'code': 'E_CONFLICT' if r['many'] else 'E_NOTFOUND'}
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
            msg = '得先说清是哪道题或疑惑是什么'
            return {'ok': False, 'err': msg, 'summary': msg}
        subject = str(op.get('subject') or '').strip()[:12] or '未分类'
        # apply 顶层的 kind 是操作名，条目类型用 item_kind（兼容 type / 旧 category 别名）
        raw_kind = op.get('item_kind') if op.get('item_kind') is not None else op.get('type')
        raw_cat = op.get('mistake_category') if op.get('mistake_category') is not None else op.get('category')
        if raw_kind in (None, '') and str(raw_cat or '').strip().lower() in (
                'mistake', 'doubt', 'question', '错题', '疑惑', '疑问', '不会'):
            kind = mistake_kind(raw_cat)
            category = ''
        else:
            kind = mistake_kind(raw_kind)
            category = mistake_category(raw_cat)
        label = mistake_kind_label(kind)
        tags = mistake_tags(op.get('tags') if op.get('tags') is not None else op.get('tag'))
        tk = today_key()
        m = {'id': new_id('mk'), 'subject': subject, 'kind': kind, 'text': text[:200],
             'why': str(op.get('why') or '').strip()[:120],
             'category': category, 'tags': tags, 'stage': 0, 'hits': 0,
             'at': datetime.now().isoformat(timespec='milliseconds'),
             'next': mistake_next(0, tk)}
        items = self._list('mistakes')
        items.append(m)
        rev = self._save_domain('mistakes', items, 'mistake_add', op.get('op_id'))
        catHint = (' · ' + category) if category else ''
        summary = '记进%s本了（%s%s），%s 再来过一遍' % (label, subject, catHint, m['next'][5:])
        return {'ok': True, 'summary': summary,
                'data': {'id': m['id'], 'kind': kind, 'kindLabel': label,
                         'category': category, 'tags': tags, 'next': m['next']},
                'sync': {'domain': 'mistakes', 'items': items, 'rev': rev, 'kind': 'mistake_add'}}

    def _op_mistake_update(self, op):
        mid = str(op.get('id') or '')
        items = self._list('mistakes')
        m = next((x for x in items if str(x.get('id') or '') == mid), None)
        if m is None:
            msg = '没找到这条记录'
            return {'ok': False, 'code': 'E_NOTFOUND', 'err': msg, 'summary': msg}
        if 'text' in op:
            text = str(op.get('text') or '').strip()
            if not text:
                msg = '内容不能空着'
                return {'ok': False, 'code': 'E_VALIDATION', 'err': msg, 'summary': msg}
            m['text'] = text[:200]
        if 'why' in op:
            m['why'] = str(op.get('why') or '').strip()[:120]
        if 'subject' in op:
            m['subject'] = str(op.get('subject') or '').strip()[:12] or '未分类'
        raw_kind = op.get('item_kind') if op.get('item_kind') is not None else op.get('type')
        if raw_kind is not None:
            m['kind'] = mistake_kind(raw_kind)
        if 'category' in op or 'mistake_category' in op:
            raw_cat = op.get('mistake_category') if 'mistake_category' in op else op.get('category')
            m['category'] = mistake_category(raw_cat)
        if 'tags' in op or 'tag' in op:
            m['tags'] = mistake_tags(op.get('tags') if 'tags' in op else op.get('tag'))
        m['updatedAt'] = datetime.now().isoformat(timespec='milliseconds')
        m['kind'] = mistake_kind(m.get('kind'))
        rev = self._save_domain('mistakes', items, 'mistake_update', op.get('op_id'))
        label = mistake_kind_label(m['kind'])
        return {'ok': True, 'summary': '已更新这条%s' % label,
                'data': {'id': m.get('id'), 'kind': m['kind'], 'kindLabel': label,
                         'subject': m.get('subject') or '未分类',
                         'category': mistake_category(m.get('category')),
                         'tags': mistake_tags(m.get('tags')),
                         'text': m.get('text') or '', 'why': m.get('why') or ''},
                'sync': {'domain': 'mistakes', 'items': items, 'rev': rev,
                         'kind': 'mistake_update'}}

    def _op_mistake_delete(self, op):
        mid = str(op.get('id') or '')
        items = self._list('mistakes')
        hit = next((m for m in items if m.get('id') == mid), None)
        if hit is None:
            msg = '没找到这条记录'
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
            msg = '没找到这条记录'
            return {'ok': False, 'err': msg, 'summary': msg}
        m['kind'] = mistake_kind(m.get('kind'))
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
        r = self._tool_find(items, op.get('keyword'), 'name', op.get('id'))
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
        saved = self.store.replace_domain('checkins', merged, source='learn_apply',
                                          action='checkin_mark',
                                          note=str(op.get('op_id') or '')[:40], bump=True)
        rev2 = self._saved_rev(saved, '打卡汇总')
        summary = '「%s」今天打上了' % t.get('name')
        return {'ok': True, 'summary': summary, 'data': {'id': t.get('id'), 'day': tk},
                'sync': [{'domain': 'checkin_tasks', 'items': items, 'rev': rev1, 'kind': 'checkin_mark'},
                         {'domain': 'checkins', 'items': merged, 'rev': rev2, 'kind': 'checkin_mark'}]}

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

    # ---------- v211：每日学习自述（总表第 14 节） ----------
    @staticmethod
    def _daylog_row(day, raw=None):
        row = raw if isinstance(raw, dict) else {}
        topics = row.get('topics')
        return {
            'id': str(row.get('id') or new_id('d')),
            'day': day,
            'study_min': max(0, int(row.get('study_min') or 0)),
            'play_min': max(0, int(row.get('play_min') or 0)),
            'topics': [str(t) for t in topics if str(t or '').strip()]
                      if isinstance(topics, list) else [],
            'note': str(row.get('note') or ''),
            'at': str(row.get('at') or ''),
        }

    def _op_day_log(self, op):
        if all(op.get(k) in (None, '', []) for k in
               ('study_min', 'play_min', 'topics', 'note')):
            return {'ok': False, 'err': '要记点什么？学习/娱乐分钟、学了什么或一句话都行'}
        day = str(op.get('day') or '')[:10]
        if parse_day(day) is None:
            day = today_key()
        mode = 'set' if str(op.get('mode') or 'add') == 'set' else 'add'

        def _mins(key):
            if op.get(key) in (None, ''):
                return None
            try:
                v = int(round(float(op.get(key))))
            except (TypeError, ValueError):
                return None
            return max(0, min(v, 24 * 60))

        study = _mins('study_min')
        play = _mins('play_min')
        topics_in = op.get('topics') if isinstance(op.get('topics'), list) else None
        note_in = op.get('note')
        if study is None and play is None and topics_in is None and not (
                note_in is not None and str(note_in).strip()):
            return {'ok': False, 'err': '分钟数没认出来，记得用分钟（3 小时=180）'}

        days = self._map('daylog')
        if not isinstance(days, dict):
            days = {}
        row = self._daylog_row(day, days.get(day))

        if study is not None:
            row['study_min'] = study if mode == 'set' else row['study_min'] + study
        if play is not None:
            row['play_min'] = play if mode == 'set' else row['play_min'] + play
        if topics_in is not None:
            clean = []
            for t in topics_in:
                s = str(t or '').strip()[:12]
                if s and s not in clean:
                    clean.append(s)
            if mode == 'set':
                row['topics'] = clean[:8]
            else:
                merged = list(row['topics'])
                for s in clean:
                    if s not in merged:
                        merged.append(s)
                row['topics'] = merged[:8]
        if note_in is not None and str(note_in).strip():
            row['note'] = str(note_in).strip()[:60]
        row['at'] = time.strftime('%Y-%m-%d %H:%M:%S')

        days[day] = row
        rev = self._save_domain('daylog', days, 'day_log', op.get('op_id'))
        verb = '改成' if mode == 'set' else '记下了'
        summary = '%s %s：学习 %d 分钟、娱乐 %d 分钟' % (
            verb, day[5:], row['study_min'], row['play_min'])
        if row['topics']:
            summary += '（%s）' % '、'.join(row['topics'][:5])
        return {'ok': True, 'summary': summary, 'data': dict(row),
                'sync': {'domain': 'daylog', 'items': days, 'rev': rev, 'kind': 'day_log'}}

    def _op_daylog_add(self, op):
        """daylog_add 别名：与 day_log 同义，兼容外部文档/客户端的命名。"""
        o = dict(op)
        if o.get('date') and not o.get('day'):
            o['day'] = o.get('date')
        return self._op_day_log(o)

    # ---------- 总表 §15：有期限的小计划与每日打卡 ----------
    @staticmethod
    def _sprint_day_parse(value, default=None):
        d = parse_day(str(value or '')[:10])
        if d is not None:
            return ymd(d)
        return default

    def _sprints(self):
        rows = self._list('sprints')
        return [dict(x) for x in rows if isinstance(x, dict)]

    def _sprint_logs(self):
        rows = self._list('sprint_logs')
        return [dict(x) for x in rows if isinstance(x, dict)]

    def _refresh_sprints(self, today=None):
        """过了 end 的进行中计划自动转 done；返回 (sprints, changed)。"""
        tk = today or today_key()
        sprints = self._sprints()
        changed = False
        for s in sprints:
            end = self._sprint_day_parse(s.get('end'))
            if s.get('status') == 'on' and end and end < tk:
                s['status'] = 'done'
                s['closedAt'] = tk
                changed = True
        return sprints, changed

    def _active_sprint(self, sprints, today, sid=None):
        sid = str(sid or '').strip()
        if sid:
            hit = next((s for s in sprints if str(s.get('id') or '') == sid), None)
            if hit is not None:
                return hit
            return None
        running = [s for s in sprints if s.get('status') == 'on'
                   and str(s.get('start') or '') <= today <= str(s.get('end') or '')]
        if running:
            return sorted(running, key=lambda x: (str(x.get('end') or ''), str(x.get('start') or '')))[0]
        on = [s for s in sprints if s.get('status') == 'on']
        if on:
            return sorted(on, key=lambda x: str(x.get('end') or ''), reverse=True)[0]
        return sorted(sprints, key=lambda x: str(x.get('end') or ''), reverse=True)[0] if sprints else None

    def _sprint_report_obj(self, sprint, logs, today=None):
        tk = today or today_key()
        start_s = self._sprint_day_parse(sprint.get('start'), tk)
        end_s = self._sprint_day_parse(sprint.get('end'), start_s)
        start_d = datetime.strptime(start_s, '%Y-%m-%d').date()
        end_d = datetime.strptime(end_s, '%Y-%m-%d').date()
        today_d = datetime.strptime(tk, '%Y-%m-%d').date()
        total_days = max(1, (end_d - start_d).days + 1)
        elapsed = max(0, min(total_days, (today_d - start_d).days + 1))
        by_day = {str(x.get('day') or ''): x for x in logs
                  if str(x.get('sid') or '') == str(sprint.get('id') or '')}
        done_days = 0
        missed_days = 0
        for i in range(elapsed):
            day = ymd(start_d + timedelta(days=i))
            row = by_day.get(day) or {}
            flag = int(row.get('done') if row.get('done') is not None else -1)
            if flag == 1:
                done_days += 1
            elif flag == 0:
                missed_days += 1
        blank_days = max(0, elapsed - done_days - missed_days)
        streak = 0
        cursor = min(today_d, end_d)
        while cursor >= start_d:
            row = by_day.get(ymd(cursor)) or {}
            if int(row.get('done') if row.get('done') is not None else -1) != 1:
                break
            streak += 1
            cursor -= timedelta(days=1)
        remaining = max(0, (end_d - today_d).days)
        day_index = max(0, min(total_days, (today_d - start_d).days + 1)) if today_d >= start_d else 0
        day_rows = []
        for day in sorted(by_day):
            row = by_day[day]
            day_rows.append({'day': day, 'plan': str(row.get('plan') or ''),
                             'note': str(row.get('note') or ''),
                             'done': int(row.get('done') if row.get('done') is not None else -1),
                             'at': str(row.get('at') or '')})
        today_row = by_day.get(tk) or {}
        today_done = int(today_row.get('done') if today_row.get('done') is not None else -1)
        return {
            'id': sprint.get('id'), 'title': sprint.get('title') or '',
            'start': start_s, 'end': end_s, 'daily': sprint.get('daily') or '',
            'why': sprint.get('why') or '', 'status': sprint.get('status') or 'on',
            'today': tk, 'totalDays': total_days, 'dayIndex': day_index,
            'elapsedDays': elapsed, 'doneDays': done_days, 'missedDays': missed_days,
            'blankDays': blank_days, 'streak': streak, 'remainingDays': remaining,
            'todayDone': today_done, 'logs': day_rows,
        }

    def sprint_overview(self, today=None):
        """今天页打卡块使用的轻量列表；没有计划时返回空列表，不新增页面区块。"""
        tk = today or today_key()
        sprints, changed = self._refresh_sprints(tk)
        if changed:
            self._save_domain('sprints', sprints, 'sprint_auto_close', 'snapshot')
        out = []
        for s in sprints:
            if s.get('status') not in ('on', 'done'):
                continue
            logs = [x for x in self._sprint_logs() if str(x.get('sid') or '') == str(s.get('id') or '')]
            rep = self._sprint_report_obj(s, logs, tk)
            if s.get('status') == 'on' or rep['end'] >= tk:
                out.append({k: rep[k] for k in (
                    'id', 'title', 'start', 'end', 'daily', 'status', 'dayIndex',
                    'totalDays', 'doneDays', 'streak', 'remainingDays', 'todayDone')})
        # 总表 §15：同一时间只突出一个当前小计划，避免多计划抢位。
        return out[:1]

    def _sprint_weekly(self, mon, sun, tk):
        """周报区间内每个仍在执行/已结束计划的本周打卡、断档与总进度。"""
        sprints, changed = self._refresh_sprints(tk)
        if changed:
            self._save_domain('sprints', sprints, 'sprint_auto_close', 'weekly_report')
        logs = self._sprint_logs()
        today = parse_day(tk) or date.today()
        out = []
        for s in sprints:
            if s.get('status') == 'dropped':
                continue
            try:
                ss = date.fromisoformat(str(s.get('start') or ''))
                se = date.fromisoformat(str(s.get('end') or ''))
            except ValueError:
                continue
            if se < mon or ss > sun:
                continue
            sid = str(s.get('id') or '')
            by_day = {}
            for row in logs:
                if str(row.get('sid') or '') == sid:
                    by_day[str(row.get('day') or '')] = row
            lo = max(mon, ss)
            hi = min(sun, se, today)
            done_week = missed_week = blank_week = 0
            cur = lo
            while cur <= hi:
                row = by_day.get(ymd(cur)) or {}
                done = int(row.get('done') if row.get('done') is not None else -1)
                if done == 1:
                    done_week += 1
                elif done == 0:
                    missed_week += 1
                else:
                    blank_week += 1
                cur += timedelta(days=1)
            rep = self._sprint_report_obj(s, [x for x in logs if str(x.get('sid') or '') == sid], tk)
            out.append({
                'id': sid,
                'title': str(s.get('title') or '小计划'),
                'status': str(s.get('status') or 'on'),
                'start': s.get('start'), 'end': s.get('end'),
                'week_done': done_week,
                'week_missed': missed_week,
                'week_blank': blank_week,
                'streak': rep.get('streak', 0),
                'done_days': rep.get('doneDays', 0),
                'total_days': rep.get('totalDays', 0),
                'remaining_days': rep.get('remainingDays', 0),
            })
        out.sort(key=lambda x: (x['status'] == 'done', str(x.get('end') or '')), reverse=False)
        return out

    def _op_sprint_start(self, op):
        title = str(op.get('title') or op.get('name') or '').strip()[:60]
        if not title:
            return {'ok': False, 'err': '小计划叫什么？例如“三周把离散过一遍”'}
        tk = today_key()
        start = self._sprint_day_parse(op.get('start'), tk)
        end = self._sprint_day_parse(op.get('end'))
        if end is None:
            return {'ok': False, 'err': '要有结束日期（YYYY-MM-DD），例如三周后是哪天'}
        if end < start:
            return {'ok': False, 'err': '结束日期不能早于开始日期'}
        daily = str(op.get('daily') or '').strip()[:120]
        why = str(op.get('why') or '').strip()[:200]
        sprints = self._sprints()
        sprint = {'id': 's' + secrets.token_hex(7), 'title': title,
                  'start': start, 'end': end, 'daily': daily, 'why': why,
                  'status': 'on', 'createdAt': time.strftime('%Y-%m-%d %H:%M:%S')}
        sprints.append(sprint)
        rev = self._save_domain('sprints', sprints, 'sprint_start', op.get('op_id'))
        days = (datetime.strptime(end, '%Y-%m-%d').date()
                - datetime.strptime(start, '%Y-%m-%d').date()).days + 1
        summary = '小计划立好了：%s，%s 到 %s 共 %d 天%s' % (
            title, start[5:], end[5:], days, ('，每天' + daily) if daily else '')
        return {'ok': True, 'summary': summary, 'data': dict(sprint),
                'sync': {'domain': 'sprints', 'items': sprints, 'rev': rev,
                          'kind': 'sprint_start'}}

    def _sprint_upsert_day(self, op, default_today=None):
        tk = default_today or today_key()
        sprints, changed = self._refresh_sprints(tk)
        sid = str(op.get('sid') or op.get('id') or '').strip()
        sprint = self._active_sprint(sprints, tk, sid)
        if sprint is None:
            if sid:
                return {'ok': False, 'err': '没找到这个小计划'}
            return {'ok': False, 'err': '还没有进行中的小计划，先立一个起止日期吧'}
        day = self._sprint_day_parse(op.get('day'), tk)
        logs = self._sprint_logs()
        row = next((x for x in logs
                    if str(x.get('sid') or '') == str(sprint.get('id') or '')
                    and str(x.get('day') or '') == day), None)
        if row is None:
            row = {'id': 'l' + secrets.token_hex(7), 'sid': sprint['id'], 'day': day,
                   'plan': '', 'note': '', 'done': -1,
                   'at': time.strftime('%Y-%m-%d %H:%M:%S')}
            logs.append(row)
        if 'plan' in op and op.get('plan') is not None:
            row['plan'] = str(op.get('plan') or '').strip()[:300]
        if 'note' in op and op.get('note') is not None:
            row['note'] = str(op.get('note') or '').strip()[:60]
        if op.get('done') is not None and str(op.get('done')) != '':
            raw = op.get('done')
            if isinstance(raw, bool):
                flag = 1 if raw else 0
            else:
                try:
                    flag = int(raw)
                except (TypeError, ValueError):
                    return {'ok': False, 'err': 'done 只接受 1（完成）、0（没做）或 -1（无记录）'}
            if flag not in (-1, 0, 1):
                return {'ok': False, 'err': 'done 只接受 -1/0/1'}
            row['done'] = flag
        row['at'] = time.strftime('%Y-%m-%d %H:%M:%S')
        rev_logs = self._save_domain('sprint_logs', logs, 'sprint_day', op.get('op_id'))
        rev_sprints = self._save_domain('sprints', sprints, 'sprint_auto_close',
                                        op.get('op_id')) if changed else 0
        rep = self._sprint_report_obj(sprint, logs, tk)
        verb = {'1': '打卡', '0': '记下没完成', '-1': '更新'}[str(row['done'])]
        summary = '%s %s已%s%s' % (
            day[5:], str(sprint.get('title') or '小计划'), verb,
            ('：' + row['note']) if row.get('note') else '')
        syncs = [{'domain': 'sprint_logs', 'items': logs, 'rev': rev_logs,
                  'kind': 'sprint_day'}]
        if changed:
            syncs.append({'domain': 'sprints', 'items': sprints, 'rev': rev_sprints,
                          'kind': 'sprint_auto_close'})
        return {'ok': True, 'summary': summary, 'data': rep, 'sync': syncs}

    def _op_sprint_day(self, op):
        return self._sprint_upsert_day(op)

    def _op_sprint_check(self, op):
        payload = dict(op or {})
        payload['day'] = today_key()
        # 高频打卡语法糖：没有显式传 done 时就是完成；只想改备注请走 sprint_day。
        if payload.get('done') in (None, ''):
            payload['done'] = 1
        return self._sprint_upsert_day(payload)

    def sprint_report(self, sid=None, active=False):
        return self._op_sprint_report({'sid': sid, 'active': active})

    def _op_sprint_report(self, op):
        tk = today_key()
        sprints, changed = self._refresh_sprints(tk)
        if changed:
            self._save_domain('sprints', sprints, 'sprint_auto_close', op.get('op_id'))
        sid = str(op.get('sid') or '').strip()
        active_only = bool(op.get('active')) and not sid
        if sid:
            sprint = self._active_sprint(sprints, tk, sid)
        elif active_only:
            sprint = self._active_sprint([s for s in sprints if s.get('status') == 'on'], tk)
        else:
            sprint = self._active_sprint(sprints, tk)
        if sprint is None:
            return {'ok': True, 'summary': '还没有小计划', 'data': None}
        logs = [x for x in self._sprint_logs()
                if str(x.get('sid') or '') == str(sprint.get('id') or '')]
        rep = self._sprint_report_obj(sprint, logs, tk)
        summary = '%s：第 %d/%d 天，已打 %d 天，连打 %d 天，断/空白 %d/%d 天，剩 %d 天' % (
            rep['title'], rep['dayIndex'], rep['totalDays'], rep['doneDays'],
            rep['streak'], rep['missedDays'], rep['blankDays'], rep['remainingDays'])
        return {'ok': True, 'summary': summary, 'data': rep}

    def day_report(self, scope='week', day=None, start=None):
        """只读汇总：scope=day 看某一天，否则看所在周（周一起）。

        v218 口径（用户拍板“直接相加”）：学习总时长 total_min =
        上课 class_min + 自述自习 study_min + 专注计时 focus_min。
        三者可能描述同一批学习时间（例如开着专注自习），相加会重复计，
        这是用户明确选择的口径；返回里同时保留三个分项，便于界面标注。
        课表内部重叠时段已在 _class_minutes_on_date 做并集去重。
        start 可直接传区间起始日（周一口径），供周报翻周按任意周查询。
        """
        days = self._map('daylog')
        if not isinstance(days, dict):
            days = {}

        def _sum(keys):
            rows = [days[k] for k in keys if isinstance(days.get(k), dict)]
            study = sum(int(r.get('study_min') or 0) for r in rows)
            play = sum(int(r.get('play_min') or 0) for r in rows)
            freq = {}
            for r in rows:
                for t in (r.get('topics') or []):
                    t = str(t or '').strip()
                    if t:
                        freq[t] = freq.get(t, 0) + 1
            top = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
            return rows, study, play, top

        def _calendar(keys):
            """7 天（或单日）的上课/专注/自述对照，即使没有自述也返回。"""
            frows = self._focus_rows_between(keys[0], keys[-1])
            cal = []
            for k in keys:
                fr = [r for r in frows
                      if str(r.get('d') or r.get('day') or '')[:10] == k]
                focus_min = sum(self._focus_min(r) for r in fr)
                class_min = self._class_minutes_on_date(k)
                raw = days.get(k)
                lr = self._daylog_row(k, raw) if isinstance(raw, dict) else None
                study_min = lr['study_min'] if lr else 0
                play_min = lr['play_min'] if lr else 0
                cal.append({
                    'day': k,
                    'class_min': class_min,
                    'focus_min': focus_min,
                    'study_min': study_min,
                    'play_min': play_min,
                    'total_min': class_min + focus_min + study_min,
                    'topics': lr['topics'] if lr else [],
                    'note': lr['note'] if lr else '',
                    'has_log': lr is not None,
                })
            return cal, frows

        if str(scope or 'week') == 'day':
            d = parse_day(str(day or start or '')) or date.today()
            key = ymd(d)
            cal, frows = _calendar([key])
            c0 = cal[0]
            r = self._daylog_row(key, days[key]) if isinstance(days.get(key), dict) else None
            empty = r is None and not c0['focus_min'] and not c0['class_min']
            return {'ok': True, 'scope': 'day', 'day': key, 'start': key, 'end': key,
                    'empty': empty,
                    'days': [r] if r else [],
                    'calendar': cal,
                    'focus_rounds': self._focus_round_view(frows),
                    'study_min': c0['study_min'], 'play_min': c0['play_min'],
                    'class_min': c0['class_min'], 'focus_min': c0['focus_min'],
                    'total_min': c0['total_min'],
                    'active_days': 1 if r else 0, 'avg_min': c0['total_min'],
                    'top_topics': [(t, 1) for t in (r['topics'] if r else [])[:3]],
                    'summary': ('这一天还没有学习记录' if empty else
                                '上课 %d、自述 %d、专注 %d，合计 %d 分钟'
                                % (c0['class_min'], c0['study_min'],
                                   c0['focus_min'], c0['total_min']))}

        base = parse_day(str(start or day or '')) or date.today()
        mon, sun = week_bounds(base)
        keys = [ymd(mon + timedelta(days=i)) for i in range(7)]
        rows, study, play, top = _sum(keys)
        cal, frows = _calendar(keys)
        class_min = sum(x['class_min'] for x in cal)
        focus_min = sum(x['focus_min'] for x in cal)
        total_min = class_min + study + focus_min
        pmon, _ = week_bounds(mon - timedelta(days=1))
        pkeys = [ymd(pmon + timedelta(days=i)) for i in range(7)]
        _, prev_study, _, _ = _sum(pkeys)
        sprint_week = self._sprint_weekly(mon, sun, today_key())
        return {
            'ok': True, 'scope': 'week',
            'start': keys[0], 'end': keys[-1], 'keys': keys,
            'sprints': sprint_week,
            'empty': not rows and not focus_min and not class_min,
            'days': [self._daylog_row(k, days[k]) for k in keys
                     if isinstance(days.get(k), dict)],
            'calendar': cal,
            'focus_rounds': self._focus_round_view(frows),
            'study_min': study, 'play_min': play,
            'class_min': class_min, 'focus_min': focus_min,
            'total_min': total_min,
            'active_days': len(rows), 'avg_min': round(total_min / 7),
            'active_avg_min': round(study / len(rows)) if rows else 0,
            'top_topics': top,
            'prev_study_min': prev_study, 'delta_min': study - prev_study,
            'summary': ('这周还没有学习记录' if (not rows and not focus_min and not class_min) else
                        '本周上课 %d、自述自习 %d、专注 %d，合计学习 %d 分钟；娱乐 %d 分钟，自述记录 %d 天'
                        % (class_min, study, focus_min, total_min, play, len(rows))),
        }

    @staticmethod
    def _diary_clean_text(text):
        s = re.sub(r'【[^】]{0,12}】', '', str(text or ''))
        s = re.sub(r'https?://\S+', '', s)
        s = re.sub(r'\s+', ' ', s).strip()
        return s[:220]

    @staticmethod
    def _diary_is_command(text):
        t = re.sub(r'[\s，。！？、~～!?.]+', '', str(text or ''))
        if not t:
            return True
        if len(t) <= 4 and re.fullmatch(r'(你好|您好|在吗|在么|嗯+|哦+|好的?|行|可以|收到|谢谢|拜拜|晚安)', t):
            return True
        return bool(re.match(
            r'^(?:请|帮我|麻烦)?(?:用QQ|在QQ|给.{0,12}(?:发|发送)|发(?:个|条)?|发送|再试|你再试试|'
            r'总结今天|今日总结|今天总结|写日记|写个日记|睡前日记|今日日记|今天的日记|'
            r'添加待办|加个待办|完成待办|打卡|记一下|记住|删掉|删除)', t))

    @classmethod
    def diary_chat_lines(cls, messages, day=None):
        """只保留当天真实对话；工具回执/错误/纯指令不作为人格日记素材。"""
        out = []
        for m in messages or []:
            if not isinstance(m, dict):
                continue
            role = str(m.get('role') or m.get('from') or '').lower()
            if role in ('assistant', 'pet', 'whale'):
                role = 'pet'
            elif role in ('user', 'me', 'human'):
                role = 'user'
            else:
                continue
            at = m.get('at') or m.get('time') or m.get('created_at') or ''
            if day and isinstance(at, str) and len(at) >= 10 and at[:10].count('-') == 2:
                # JS toISOString 是 UTC；前端通常已按本地日过滤。这里只挡明显别的日期。
                if at[:10] < day:
                    continue
            text = cls._diary_clean_text(m.get('text') or m.get('content') or '')
            if not text or text.startswith('·') or text.startswith('{'):
                continue
            if cls._diary_is_command(text):
                # 指令可计入互动轮数，但不适合作为“他说过的心事”引用。
                out.append({'role': role, 'text': '', 'command': True})
                continue
            out.append({'role': role, 'text': text, 'command': False})
        return out[-100:]

    @staticmethod
    def _diary_moods(user_texts):
        joined = ' '.join(user_texts)
        pairs = [
            (r'累|疲惫|困|撑不住|没力气', '说过累或困'),
            (r'焦虑|烦|压力|崩|慌|担心|害怕', '流露过焦虑或压力'),
            (r'难过|伤心|委屈|哭|低落|emo', '有难过的时刻'),
            (r'开心|高兴|不错|爽|顺利|喜欢|太好了', '提到开心或顺利的事'),
            (r'生气|气死|讨厌|烦', '有点情绪'),
        ]
        out = []
        for pat, label in pairs:
            if re.search(pat, joined) and label not in out:
                out.append(label)
        return out[:2]

    def diary_facts(self, day=None, extra=None, messages=None):
        """汇总真实活动与对话线索；活动数据只作背景，人格日记以聊天为主。"""
        key = str(day or today_key())[:10]
        if parse_day(key) is None:
            key = today_key()
        report = self.day_report('day', key)
        completed, open_todos = [], []
        for t in self._todos():
            if not isinstance(t, dict):
                continue
            text = str(t.get('text') or '').strip()
            if not text:
                continue
            done_day = str(t.get('date') or '')[:10]
            done_at = t.get('doneAt') or t.get('done_at')
            if t.get('done') and done_at:
                try:
                    done_day = ymd(datetime.fromtimestamp(int(done_at) / 1000).date())
                except (TypeError, ValueError, OSError):
                    pass
            if t.get('done'):
                if done_day == key:
                    completed.append(text[:18])
            elif str(t.get('date') or '')[:10] <= key:
                open_todos.append(text[:18])

        checkins = []
        for task in self._list('checkin_tasks'):
            name = str(task.get('name') or '').strip()
            if name:
                checkins.append({'name': name[:18], 'done': bool((task.get('days') or {}).get(key))})
        ck_done = sum(1 for x in checkins if x['done'])
        row = report.get('days')[0] if report.get('days') else {}
        extra = extra if isinstance(extra, dict) else {}
        try:
            chat_count = max(0, int(extra.get('chat_count') or 0))
        except (TypeError, ValueError):
            chat_count = 0
        care_note = str(extra.get('care_note') or '').strip()[:60]
        chat_messages = messages if messages is not None else extra.get('messages')
        lines = self.diary_chat_lines(chat_messages, key)
        quoted = []
        user_texts = []
        for ln in lines:
            if ln.get('role') != 'user' or not ln.get('text'):
                continue
            txt = ln['text']
            user_texts.append(txt)
            if len(txt) >= 7 and re.search(r'我|今天|感觉|觉得|学|做|课|题|饭|睡|累|开心|难过|烦', txt):
                q = txt[:42]
                if q not in quoted:
                    quoted.append(q)
        moods = self._diary_moods(user_texts)
        substantive_user = [x for x in user_texts if len(x) >= 4]
        pet_count = sum(1 for x in lines if x.get('role') == 'pet')
        chat_count = max(chat_count, len([x for x in lines if x.get('text') or x.get('command')]))
        has_activity = bool(
            completed or open_todos or ck_done or checkins or
            report.get('focus_min') or report.get('class_min') or
            report.get('study_min') or report.get('play_min') or
            row.get('topics') or row.get('note')
        )
        has_chat = bool(substantive_user and (pet_count or len(substantive_user) >= 2)) or bool(care_note)
        return {
            'day': key,
            'user_name': str(extra.get('user_name') or extra.get('nickname') or '鱼汤')[:16],
            'completed': completed[:5],
            'completed_count': len(completed),
            'open_todos': open_todos[:5],
            'open_count': len(open_todos),
            'checkins': checkins[:8],
            'checkin_done': ck_done,
            'checkin_total': len(checkins),
            'class_min': int(report.get('class_min') or 0),
            'focus_min': int(report.get('focus_min') or 0),
            'study_min': int(report.get('study_min') or 0),
            'play_min': int(report.get('play_min') or 0),
            'total_min': int(report.get('total_min') or 0),
            'topics': list(row.get('topics') or [])[:5],
            'note': str(row.get('note') or ''),
            'chat_count': chat_count,
            'user_count': len(user_texts),
            'pet_count': pet_count,
            'quotes': quoted[:2],
            'moods': moods,
            'care_note': care_note,
            'has_activity': has_activity,
            'has_chat': has_chat,
            # 兼容旧测试/调用方：has_data 表示存在任意真实域数据。
            'has_data': has_activity or chat_count or care_note,
            'can_compose': has_chat,
        }

    @staticmethod
    def diary_compose(facts):
        """人格日记兜底：围绕真实对话和情绪线索，不把它写成任务完成报告。"""
        f = facts if isinstance(facts, dict) else {}
        if not f.get('can_compose'):
            return ''
        day = str(f.get('day') or today_key())[5:].replace('-', '月') + '日'
        name = str(f.get('user_name') or '鱼汤')
        n = int(f.get('chat_count') or 0)
        if n > 0:
            text = '%s夜里，我和%s说了约%d句话。' % (day, name, n)
        else:
            text = '%s夜里，我记着%s今天留下的一点心情。' % (day, name)

        quotes = [str(x) for x in (f.get('quotes') or []) if str(x).strip()]
        moods = [str(x) for x in (f.get('moods') or []) if str(x).strip()]
        if quotes:
            text += '他提到“%s”。' % quotes[0][:38]
        elif moods:
            text += '他%s。' % moods[0]
        elif str(f.get('care_note') or '').strip():
            text += str(f['care_note'])[:38] + '。'
        else:
            topics = [str(x) for x in (f.get('topics') or []) if str(x).strip()]
            if topics:
                text += '他今天还在忙%s。' % '、'.join(topics[:1])
            else:
                text += '这些对话里有他真实的一天。'

        if len(quotes) > 1 and len(text) < 82:
            text += '也说到“%s”。' % quotes[1][:28]
        if moods and quotes and len(text) < 92:
            text += '我留意到他%s。' % moods[0]
        if len(text) < 40:
            text += '我想好好记住这些细节，之后再主动问问他后来怎么样。'
        if len(text) > 120:
            text = text[:119].rstrip('；，、“') + '。'
        return text

    def _op_diary_save(self, op):
        day = str(op.get('day') or '')[:10]
        if parse_day(day) is None:
            day = today_key()
        # v222：人格日记与“总结今天”分离；v242 起直接存独立 diary 域，不再写进长期记忆。
        diary_key = 'pet-diary:' + day
        days = self._map('diary')
        old = days.get(day)
        if isinstance(old, dict):
            return {'ok': True, 'already': True, 'id': old.get('id'),
                    'diaryKey': diary_key,
                    'summary': '今天的睡前日记已经留过了',
                    'data': {'id': old.get('id'), 'diaryKey': diary_key, 'text': old.get('text')}}

        facts_in = op.get('facts') if isinstance(op.get('facts'), dict) else {}
        messages = op.get('messages') if isinstance(op.get('messages'), list) else op.get('chat')
        facts = self.diary_facts(day, facts_in, messages)
        text = str(op.get('text') or '').strip()
        # 模型稿必须落在约定长度；不合格时用真实聊天线索兜底，避免空泛长文或截断半句。
        if not (40 <= len(text) <= 120):
            text = self.diary_compose(facts)
        if not text or not facts.get('can_compose'):
            return {'ok': False, 'code': 'E_EMPTY_CHAT_DAY',
                    'err': '今天还没有足够的真实对话可写人格日记；事务总结请用“总结今天”'}

        rec = {
            'id': new_id('diary'), 'day': day, 'diaryKey': diary_key,
            'kind': 'companion', 'text': text, 'facts': facts,
            'at': datetime.now().isoformat(),
        }
        days[day] = rec
        saved = self.store.replace_domain('diary', days, source='learn_apply',
                                          action='diary_save', note=str(op.get('op_id') or '')[:40],
                                          bump=True)
        drev = self._saved_rev(saved, '日记')
        sync = {'domain': 'diary', 'items': days, 'rev': drev,
                'touched': [], 'kind': 'diary_save'}
        return {'ok': True, 'id': rec['id'], 'diaryKey': diary_key,
                'summary': text, 'data': {'id': rec['id'], 'text': text, 'facts': facts},
                'sync': sync}

    @staticmethod
    def _focus_round_view(rows):
        def _m(r):
            try:
                v = r.get('min') if r.get('min') is not None else r.get('minutes')
                return max(0, int(round(float(v or 0))))
            except (TypeError, ValueError):
                return 0
        out = []
        for r in rows or []:
            if not isinstance(r, dict):
                continue
            out.append({
                'day': str(r.get('d') or r.get('day') or '')[:10],
                'min': _m(r),
                'todo': str(r.get('todo') or ''),
                'recall': str(r.get('recall') or ''),
                'at': r.get('at') or 0,
            })
        out.sort(key=lambda x: str(x.get('at') or 0), reverse=True)
        return out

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

    # ---------- 性格 ----------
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
                          'kind': mistake_kind(m.get('kind')),
                          'kindLabel': mistake_kind_label(m.get('kind')),
                          'text': m.get('text') or ''}
                         for m in mistake_due(self._list('mistakes'), raw or today)],
            'goals': [{'id': g.get('id') or '', 'title': g.get('title') or '',
                       'status': g.get('status') or 'active',
                       'steps': [{'text': s.get('text') or '', 'done': bool(s.get('done'))}
                                 for s in (g.get('steps') or [])]}
                      for g in self._list('goals')],
        }
        out = plan_evening(ctx)
        out['source'] = 'python'
        return out

    # ---------- 复习计划写入 handler（v246 学习平台） ----------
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