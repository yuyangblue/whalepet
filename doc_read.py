# -*- coding: utf-8 -*-
"""文档取字（v184）。

只做「把字拿出来」这一件事，不排版、不认表格样式：
- PDF 用 pypdf（纯 Python，已进包）；
- Word / Excel 直接用标准库拆 zip + XML，不为两种格式各挂一个依赖；
- 纯文本按 utf-8 → utf-8-sig → gbk → latin-1 依次试，命中就停。
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

MAX_CHARS = 12000
_W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
_S = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
_R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'


def _clip(text: str, max_chars: int) -> dict:
    text = str(text or '')
    n = len(text)
    cap = max(500, int(max_chars or MAX_CHARS))
    return {'text': text[:cap], 'chars': n, 'clipped': n > cap}


def read_plain(path: Path, max_chars: int = MAX_CHARS) -> dict:
    raw = Path(path).read_bytes()
    for enc in ('utf-8-sig', 'utf-8', 'gb18030', 'big5', 'latin-1'):
        try:
            return _clip(raw.decode(enc), max_chars)
        except Exception:
            continue
    return _clip(raw.decode('utf-8', 'replace'), max_chars)


def read_pdf(path: Path, max_chars: int = MAX_CHARS, start: int = 1, end: int = 0) -> dict:
    try:
        from pypdf import PdfReader
    except Exception as e:                       # 包里没带 pypdf 时给明确原因
        return {'err': '这个版本没带 PDF 解析（%r）' % (e,)}
    try:
        rd = PdfReader(str(path))
        total = len(rd.pages)
        a = max(1, int(start or 1))
        b = min(total, int(end or total)) if total else 0
        if b < a:
            return {'err': '页码范围不对：%d-%d，共 %d 页' % (a, b, total)}
        parts = []
        for i in range(a - 1, b):
            try:
                parts.append('--- 第 %d 页 ---\n%s' % (i + 1, rd.pages[i].extract_text() or ''))
            except Exception as e:
                parts.append('--- 第 %d 页 ---（读不出来：%r）' % (i + 1, e))
        out = _clip('\n'.join(parts), max_chars)
        out.update({'pages': total, 'range': [a, b]})
        return out
    except Exception as e:
        return {'err': 'PDF 打不开：%r' % (e,)}


def read_docx(path: Path, max_chars: int = MAX_CHARS) -> dict:
    if Path(path).suffix.lower() == '.doc':
        return {'err': '老的 .doc 读不了，用 Word 另存为 .docx'}
    try:
        with zipfile.ZipFile(str(path)) as z:
            xml = z.read('word/document.xml')
    except KeyError:
        return {'err': '这个 .docx 里没有正文（可能是 .doc 改名的）'}
    except Exception as e:
        return {'err': 'Word 打不开：%r' % (e,)}
    try:
        root = ET.fromstring(xml)
    except Exception as e:
        return {'err': 'Word 正文解析失败：%r' % (e,)}
    lines = []
    for p in root.iter(_W + 'p'):
        buf = []
        for node in p.iter():
            if node.tag == _W + 't' and node.text:
                buf.append(node.text)
            elif node.tag == _W + 'tab':
                buf.append('\t')
            elif node.tag == _W + 'br':
                buf.append('\n')
        lines.append(''.join(buf))
    body = '\n'.join(x for x in lines if x.strip() != '')
    out = _clip(re.sub(r'\n{3,}', '\n\n', body), max_chars)
    out['paras'] = len(lines)
    return out


def _shared_strings(z: zipfile.ZipFile) -> list:
    try:
        root = ET.fromstring(z.read('xl/sharedStrings.xml'))
    except Exception:
        return []
    out = []
    for si in root.findall(_S + 'si'):
        out.append(''.join(t.text or '' for t in si.iter(_S + 't')))
    return out


def _sheet_names(z: zipfile.ZipFile) -> list:
    try:
        root = ET.fromstring(z.read('xl/workbook.xml'))
    except Exception:
        return []
    names = []
    for sh in root.iter(_S + 'sheet'):
        names.append(sh.get('name') or ('Sheet%d' % (len(names) + 1)))
    return names


def _col_index(ref: str) -> int:
    m = re.match(r'([A-Z]+)', ref or '')
    if not m:
        return 0
    n = 0
    for ch in m.group(1):
        n = n * 26 + (ord(ch) - 64)
    return max(0, n - 1)


def read_xlsx(path: Path, max_chars: int = MAX_CHARS, sheet: str = '', max_rows: int = 200) -> dict:
    try:
        z = zipfile.ZipFile(str(path))
    except Exception as e:
        return {'err': 'Excel 打不开：%r' % (e,)}
    with z:
        shared = _shared_strings(z)
        names = _sheet_names(z)
        sheets = sorted(n for n in z.namelist() if re.match(r'xl/worksheets/sheet\d+\.xml$', n))
        if not sheets:
            return {'err': '这个表格里没有工作表'}
        want = str(sheet or '').strip()
        idx = 0
        if want:
            if want in names:
                idx = names.index(want)
            elif want.isdigit():
                idx = max(0, min(len(sheets) - 1, int(want) - 1))
            else:
                return {'err': '没有这个工作表：%s（有 %s）' % (want, '、'.join(names) or '未知')}
        idx = min(idx, len(sheets) - 1)
        try:
            root = ET.fromstring(z.read(sheets[idx]))
        except Exception as e:
            return {'err': '工作表解析失败：%r' % (e,)}
        rows = []
        for row in root.iter(_S + 'row'):
            cells = {}
            for c in row.findall(_S + 'c'):
                pos = _col_index(c.get('r') or '')
                t = c.get('t') or ''
                val = ''
                if t == 'inlineStr':
                    val = ''.join(x.text or '' for x in c.iter(_S + 't'))
                else:
                    v = c.find(_S + 'v')
                    raw = v.text if v is not None else ''
                    if t == 's':
                        try:
                            val = shared[int(raw)]
                        except Exception:
                            val = ''
                    else:
                        val = raw or ''
                if val != '':
                    cells[pos] = str(val)
            if cells:
                width = max(cells) + 1
                rows.append('\t'.join(cells.get(i, '') for i in range(width)))
            if len(rows) >= max(100, int(max_rows or 200)):
                break
        head = '工作表：%s（第 %d/%d 个）' % (names[idx] if idx < len(names) else ('Sheet%d' % (idx + 1)),
                                            idx + 1, len(sheets))
        out = _clip(head + '\n' + '\n'.join(rows), max_chars)
        out['rows'] = len(rows)
        return out


def read_any(path, max_chars: int = MAX_CHARS, start: int = 1, end: int = 0,
             sheet: str = '', max_rows: int = 200) -> dict:
    p = Path(str(path or ''))
    if not p.is_file():
        return {'err': '没有这个文件：%s' % p}
    ext = p.suffix.lower()
    if ext == '.pdf':
        return read_pdf(p, max_chars, start, end)
    if ext in ('.docx', '.doc'):
        return read_docx(p, max_chars)
    if ext in ('.xlsx', '.xls'):
        return read_xlsx(p, max_chars, sheet, max_rows)
    return read_plain(p, max_chars)