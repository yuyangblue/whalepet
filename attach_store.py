# -*- coding: utf-8 -*-
"""聊天附件落盘（v184）。

拖进来 / 粘贴进来 / 从对话框选中的文件，统一复制到 `Documents/WhalePet/inbox/<日期>/`，
再返回一条可以直接交给工具读取的条目。放在这个目录有两个原因：
它本来就是 `file_read` 的默认白名单根，而且和笔记库挨着，用户自己也能找到。
"""
from __future__ import annotations

import base64
import datetime
import re
from pathlib import Path

MAX_BYTES = 40 * 1024 * 1024          # 单个附件上限，超过就让用户自己压缩
TEXT_EXT = {
    '.md', '.txt', '.log', '.csv', '.tsv', '.json', '.yaml', '.yml', '.ini', '.toml',
    '.py', '.js', '.mjs', '.ts', '.tsx', '.jsx', '.vue', '.html', '.htm', '.css',
    '.c', '.h', '.cpp', '.hpp', '.java', '.rs', '.go', '.rb', '.php', '.sh', '.bat',
    '.ps1', '.tex', '.sql', '.xml', '.srt', '.vtt',
}
IMAGE_EXT = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.ico'}
ARCHIVE_EXT = {'.zip', '.7z', '.rar', '.tar', '.gz', '.bz2', '.xz'}
MEDIA_EXT = {'.mp3', '.wav', '.flac', '.m4a', '.ogg', '.mp4', '.mkv', '.avi', '.mov', '.webm',
             '.exe', '.dll', '.so', '.pyd', '.bin', '.dat', '.db', '.sqlite', '.pptx', '.ppt'}
_BAD = re.compile(r'[\\/:*?"<>|\r\n\t\x00-\x1f]')


def is_binary(name: str) -> bool:
    '''这些后缀按文本读只会出来乱码，读取前先拦住。'''
    return Path(str(name or '')).suffix.lower() in (IMAGE_EXT | ARCHIVE_EXT | MEDIA_EXT)


def inbox_root() -> Path:
    return Path.home() / 'Documents' / 'WhalePet' / 'inbox'


def today_dir() -> Path:
    d = inbox_root() / datetime.date.today().strftime('%Y-%m-%d')
    d.mkdir(parents=True, exist_ok=True)
    return d


def kind_of(name: str) -> str:
    ext = Path(str(name or '')).suffix.lower()
    if ext in TEXT_EXT:
        return 'text'
    if ext == '.pdf':
        return 'pdf'
    if ext in ('.docx', '.doc'):
        return 'doc'
    if ext in ('.xlsx', '.xls', '.csv'):
        return 'sheet'
    if ext in ('.pptx', '.ppt'):
        return 'slide'
    if ext in IMAGE_EXT:
        return 'image'
    if ext in ARCHIVE_EXT:
        return 'archive'
    return 'other'


def safe_name(name: str) -> str:
    base = Path(str(name or '')).name.strip()
    base = _BAD.sub('_', base).strip(' .')
    if not base:
        base = 'file'
    stem, dot, ext = base.rpartition('.')
    if not dot:
        stem, ext = base, ''
    stem = stem[:60] or 'file'
    ext = ext[:12]
    return (stem + ('.' + ext if ext else ''))


def _dedupe(folder: Path, name: str) -> Path:
    p = folder / name
    if not p.exists():
        return p
    stem, dot, ext = name.rpartition('.')
    if not dot:
        stem, ext = name, ''
    for i in range(1, 200):
        cand = folder / ('%s (%d)%s' % (stem, i, ('.' + ext) if ext else ''))
        if not cand.exists():
            return cand
    return folder / ('%s-%d%s' % (stem, int(datetime.datetime.now().timestamp()), ('.' + ext) if ext else ''))


def entry_of(path: Path) -> dict:
    path = Path(path)
    try:
        size = path.stat().st_size
    except Exception:
        size = 0
    return {
        'name': path.name,
        'path': str(path),
        'kb': max(1, int(round(size / 1024.0))) if size else 0,
        'kind': kind_of(path.name),
        'at': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'),
    }


def decode_b64(text: str) -> bytes:
    raw = str(text or '')
    if ',' in raw[:120] and raw[:60].lower().startswith('data:'):
        raw = raw.split(',', 1)[1]
    raw = raw.strip().replace('\n', '').replace('\r', '')
    if not raw:
        return b''
    return base64.b64decode(raw + '=' * (-len(raw) % 4))


def save_bytes(name: str, data: bytes) -> dict:
    '''拖拽/粘贴上传：浏览器的 File 拿不到真实路径，只能把字节送到这边落盘。'''

    if not data:
        return {'ok': False, 'err': '这个文件是空的'}
    if len(data) > MAX_BYTES:
        return {'ok': False, 'err': '文件超过 %d MB，先压缩一下' % (MAX_BYTES // 1024 // 1024)}
    folder = today_dir()
    p = _dedupe(folder, safe_name(name))
    p.write_bytes(data)
    return {'ok': True, 'entry': entry_of(p)}


def copy_in(src) -> dict:
    '''本地已有文件（文件对话框选的）：复制一份进收件箱，原文件不动。'''

    sp = Path(str(src or ''))
    if not sp.is_file():
        return {'ok': False, 'err': '没有这个文件：%s' % sp}
    try:
        size = sp.stat().st_size
    except Exception:
        size = 0
    if size > MAX_BYTES:
        return {'ok': False, 'err': '文件超过 %d MB，先压缩一下' % (MAX_BYTES // 1024 // 1024)}
    folder = today_dir()
    p = _dedupe(folder, safe_name(sp.name))
    if size:
        p.write_bytes(sp.read_bytes())
    else:
        p.touch()
    return {'ok': True, 'entry': entry_of(p)}


def note_of(entries) -> str:
    '''把附件写进给模型看的那段文字；界面只显示文件名。'''

    rows = []
    for e in entries or []:
        if not isinstance(e, dict):
            continue
        rows.append('- %s（%s KB，%s）：%s' % (e.get('name') or '', e.get('kb') or 0,
                                             e.get('kind') or 'other', e.get('path') or ''))
    if not rows:
        return ''
    return '\n\n[本轮附件]\n' + '\n'.join(rows) + \
        '\n（要看内容就用 file_read；PDF 用 pdf_text，Word 用 docx_text，Excel 用 xlsx_text。）'