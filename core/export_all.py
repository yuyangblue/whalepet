# -*- coding: utf-8 -*-
"""糯米 · 全量数据导出（v4 计划 F3）

只走标准库（zipfile / sqlite3 / json），不依赖前端、不联网。把聊天原文、
学习域记录、记忆文件打包成一个 zip，便于备份或迁移到另一台机器。

口径：
- 聊天：chat.db 里 visible 消息，按 at_ms 升序；hidden 分支不进包。
- 学习：domain.db 白名单域逐域读成 JSON；错题另出一份可读 Markdown 表。
- 脱敏：已知密钥字段（api_key / token / secret / password …）值替换为
  `[已脱敏]`；正文里的本机绝对路径替换为 `<本地路径>`；files.json /
  chatkey.bin / plugins.json / state.json / backups / update / plugins 目录
  一律不进包。包里不存对话正文以外的敏感配置。

对外主入口：
    build_export(app_dir, out_dir, version, ...) -> {'ok', 'path', 'manifest'}

纯函数（messages_markdown / mistakes_markdown / scrub_obj / resolve_path）
可在隔离 APPDATA 下单测。
"""
from __future__ import annotations

import json
import re
import zipfile
from datetime import datetime
from pathlib import Path

# 不进包的文件名（精确匹配）
EXCLUDE_FILES = {
    'files.json', 'chatkey.bin', 'plugins.json', 'state.json',
    'data.json.prev', 'bg_runs.json',
}
# 不进包的顶层目录
EXCLUDE_DIRS = {'backups', 'update', '__pycache__', 'plugins', 'dist', 'release',
                'build', 'baseline', '_internal', 'assets', 'webui', 'frontend'}

# 命中这些子串的键名，值整体脱敏
_SECRET_MARKS = ('api_key', 'apikey', 'token', 'secret', 'password', 'passwd',
                 'secretkey', 'access_key', 'auth')
# 精确匹配的敏感字段名（避免把 keyword / monkey 之类误伤）
_SECRET_EXACT = frozenset({'key', 'private_key', 'appkey', 'app_key'})

# 本机绝对路径：Windows 盘符 / POSIX 家目录
_PATH_RE = re.compile(r'(?:[A-Za-z]:\\[^\s"\'，。）)】\]]*|/home/[^\s"\'，。）)】\]]*'
                      r'|/Users/[^\s"\'，。）)】\]]*|/root/[^\s"\'，。）)】\]]*)')

# 导出的学习域（inbox 不导出：那是信箱，不是用户资料）
LEARN_DOMAINS = (
    'todos', 'dues', 'focus', 'courses', 'checkins', 'checkin_tasks',
    'mistakes', 'schedules', 'goals', 'memory', 'done_days', 'persona',
)

ROLE_LABEL = {'user': '我', 'assistant': '糯米', 'bot': '糯米'}


# ---------- 脱敏 ----------

def scrub_text(s):
    """正文里的本机路径打码；非字符串原样返回。"""
    if not isinstance(s, str):
        return s
    return _PATH_RE.sub('<本地路径>', s)


def _is_secret_key(k):
    k = str(k or '').strip().lower()
    return k in _SECRET_EXACT or any(mark in k for mark in _SECRET_MARKS)


def scrub_obj(obj):
    """递归脱敏：密钥字段值打码，字符串里的路径打码。"""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if _is_secret_key(k):
                out[k] = '[已脱敏]'
            else:
                out[k] = scrub_obj(v)
        return out
    if isinstance(obj, list):
        return [scrub_obj(v) for v in obj]
    if isinstance(obj, str):
        return scrub_text(obj)
    return obj


# ---------- Markdown 拼装 ----------

def _role_label(role):
    return ROLE_LABEL.get(str(role or ''), str(role or '对话'))


def _hm(at):
    s = str(at or '')
    return s[11:16] if len(s) >= 16 else s


def messages_markdown(rows):
    """聊天原文 -> Markdown，按时间升序；think 折叠成引用块。"""
    lines = ['# 聊天记录', '']
    last_date = ''
    for m in rows or []:
        if not isinstance(m, dict):
            continue
        text = str(m.get('text') or '').strip()
        if not text:
            continue
        at = str(m.get('at') or '')
        date = at[:10]
        if date and date != last_date:
            lines += ['', '## ' + date, '']
            last_date = date
        lines.append('**%s** %s' % (_role_label(m.get('role')), _hm(at)))
        lines.append('')
        for ln in text.splitlines():
            lines.append(ln)
        think = str(m.get('think') or '').strip()
        if think:
            lines += ['', '> 思考：' + think.replace('\n', '\n> ')]
        lines.append('')
    return '\n'.join(lines).rstrip() + '\n'


def mistakes_markdown(items):
    """错题 -> 顶格表格，前后空行；空数据走空态段。"""
    md = ['# 错题本', '']
    rows = [m for m in (items or []) if isinstance(m, dict)]
    if not rows:
        md += ['- 还没有记下错题', '']
        return '\n'.join(md)
    md += ['| 题目 | 科目 | 下次复习 | 阶段 | 状态 |',
           '| --- | --- | --- | --- | --- |']
    for m in rows:
        archived = bool(m.get('archived'))
        status = '已记住' if archived else '复习中'
        stage = m.get('level', m.get('stage', ''))
        md.append('| %s | %s | %s | %s | %s |' % (
            str(m.get('text') or m.get('subject') or '').replace('|', '/'),
            str(m.get('subject') or '').replace('|', '/'),
            str(m.get('next_due') or m.get('next') or ''),
            stage, status))
    md.append('')
    return '\n'.join(md)


# ---------- 路径与命名 ----------

def resolve_path(out_dir, day, now=None):
    """WhalePet-export-YYYYMMDD.zip；同日重复加 -2 / -3，不覆盖已有文件。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = str(day or '')
    base = 'WhalePet-export-%s' % stamp
    candidate = out_dir / (base + '.zip')
    n = 2
    while candidate.exists():
        candidate = out_dir / ('%s-%d.zip' % (base, n))
        n += 1
    return candidate


# ---------- 收集 ----------

def _read_domain(store, name):
    if store is None:
        return []
    try:
        val = store.read_domain(name, [])
    except Exception:
        return []
    return val if isinstance(val, list) else list(val.values()) if isinstance(val, dict) else []


def collect(app_dir, domain_store=None, chat_store=None):
    """从应用目录收集待打包内容。store 可由调用方注入（便于单测）。"""
    app_dir = Path(app_dir)
    data = {'messages': [], 'learn': {}, 'memory_text': '', 'data_obj': None}

    # 聊天原文
    if chat_store is not None:
        try:
            data['messages'] = chat_store.all() or []
        except Exception:
            data['messages'] = []

    # 学习域
    if domain_store is not None:
        for name in LEARN_DOMAINS:
            data['learn'][name] = _read_domain(domain_store, name)

    # 记忆文件（纯文本，直接收）
    mem = app_dir / 'memory.md'
    if mem.is_file():
        try:
            data['memory_text'] = mem.read_text(encoding='utf-8')
        except Exception:
            data['memory_text'] = ''

    # data.json 作为兼容快照（脱敏后收）
    dj = app_dir / 'data.json'
    if dj.is_file():
        try:
            data['data_obj'] = json.loads(dj.read_text(encoding='utf-8'))
        except Exception:
            data['data_obj'] = None

    return data


def _line_count(text):
    return text.count('\n') + (1 if text else 0)


def build_export(app_dir, out_dir, version, collected=None, now=None,
                 domain_store=None, chat_store=None):
    """打包主入口。返回 {'ok', 'path', 'manifest'}。"""
    app_dir = Path(app_dir)
    if collected is None:
        collected = collect(app_dir, domain_store=domain_store, chat_store=chat_store)

    now = now or datetime.now()
    stamp = now.strftime('%Y%m%d')
    out_path = resolve_path(out_dir, stamp, now=now)

    learn = collected.get('learn') or {}
    messages = collected.get('messages') or []
    entries = []  # (arcname, bytes)

    # 聊天
    msg_md = messages_markdown(messages)
    entries.append(('chat/messages.md', msg_md.encode('utf-8')))

    # 学习域 JSON（脱敏）
    learn_scrubbed = scrub_obj(learn)
    for name, items in learn_scrubbed.items():
        payload = json.dumps(items, ensure_ascii=False, indent=1)
        entries.append(('learn/%s.json' % name, payload.encode('utf-8')))

    # 错题可读表
    mistakes_md = mistakes_markdown(learn.get('mistakes') or [])
    entries.append(('learn/mistakes.md', mistakes_md.encode('utf-8')))

    # 记忆文件
    mem_text = str(collected.get('memory_text') or '')
    if mem_text:
        entries.append(('learn/memory.md', scrub_text(mem_text).encode('utf-8')))

    # data.json 快照（脱敏）
    if collected.get('data_obj') is not None:
        dj = json.dumps(scrub_obj(collected['data_obj']), ensure_ascii=False, indent=1)
        entries.append(('learn/data.json', dj.encode('utf-8')))

    # meta
    version_info = {'version': str(version or ''), 'exported_at': now.isoformat(timespec='seconds')}
    entries.append(('meta/version.json', json.dumps(version_info, ensure_ascii=False, indent=1).encode('utf-8')))

    entry_meta = []
    counts = {'messages': len(messages)}
    for name, items in learn.items():
        counts[name] = len(items)
    for arc, blob in entries:
        entry_meta.append({'name': arc, 'bytes': len(blob),
                           'lines': _line_count(blob.decode('utf-8', errors='replace'))})
    manifest = {'generated_at': now.isoformat(timespec='seconds'), 'version': str(version or ''),
                'counts': counts, 'entries': entry_meta,
                'entry_count': len(entry_meta)}
    entries.append(('meta/manifest.json',
                    json.dumps(manifest, ensure_ascii=False, indent=1).encode('utf-8')))

    with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for arc, blob in entries:
            zf.writestr(arc, blob)

    manifest['path'] = str(out_path)
    return {'ok': True, 'path': str(out_path), 'manifest': manifest}
