# -*- coding: utf-8 -*-
"""多模态图片工具：把本地文件 / dataUrl / http(s) 链接压成模型可用的 data URL，
以及把聊天消息上的 images 列表展开成 OpenAI/DeepSeek 多模态 content。

从 main.py 抽出；依赖通过参数注入，main.py 保留薄转发层以兼容现有 monkeypatch 测试。
"""
from __future__ import annotations

import base64
import io
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

VISION_IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp'}
VISION_MIME_BY_EXT = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
                      '.gif': 'image/gif', '.webp': 'image/webp', '.bmp': 'image/bmp'}
VISION_MAX_IMAGES = 4
VISION_KEEP_IMAGE_TURNS = 2
VISION_MAX_SIDE = 1600


def image_bytes_data_url(raw: bytes, mime: str = '', max_side: int = VISION_MAX_SIDE) -> Tuple[Optional[str], str]:
    """把图片字节压成 data:image/...;base64,...（本地文件 / 网络 / dataUrl 共用）。"""
    try:
        from PIL import Image, ImageOps
    except Exception as e:
        return None, '缺少图片读取组件：%s' % str(e)[:80]
    try:
        with Image.open(io.BytesIO(raw)) as im:
            try:
                im = ImageOps.exif_transpose(im)
            except Exception:
                pass
            if getattr(im, 'is_animated', False):
                im.seek(0)
            has_alpha = im.mode in ('RGBA', 'LA') or (im.mode == 'P' and 'transparency' in im.info)
            im = im.convert('RGBA' if has_alpha else 'RGB')
            w, h = im.size
            if max(w, h) > max_side:
                scale = max_side / float(max(w, h))
                im = im.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
                               Image.Resampling.LANCZOS)
            fmt = str(mime or '').lower()
            use_png = has_alpha or fmt in ('image/png', 'image/gif', 'image/webp', 'image/bmp')
            buf = io.BytesIO()
            if use_png:
                im.save(buf, format='PNG', optimize=True)
                out_mime = 'image/png'
                out = buf.getvalue()
                if len(out) > 12 * 1024 * 1024 and not has_alpha:
                    buf = io.BytesIO()
                    im.save(buf, format='JPEG', quality=86, optimize=True)
                    out_mime = 'image/jpeg'
                    out = buf.getvalue()
            else:
                im.save(buf, format='JPEG', quality=88, optimize=True)
                out_mime = 'image/jpeg'
                out = buf.getvalue()
    except Exception as e:
        return None, '图片解析失败：%s' % str(e)[:120]
    if len(out) > 20 * 1024 * 1024:
        return None, '图片太大（%d KB），先压缩一下' % (len(out) // 1024)
    return 'data:%s;base64,%s' % (out_mime, base64.b64encode(out).decode('ascii')), ''


def image_data_url(path: Any, max_side: int = VISION_MAX_SIDE,
                   image_exts: Optional[set] = None, mime_by_ext: Optional[dict] = None,
                   load_image_source: Optional[Callable] = None) -> Tuple[Optional[str], str]:
    """把本机图片 / 聊天 dataUrl / http(s) 图片链接读成多模态模型可用的 data URL。"""
    exts = image_exts if image_exts is not None else VISION_IMAGE_EXTS
    mimes = mime_by_ext if mime_by_ext is not None else VISION_MIME_BY_EXT
    s = str(path or '').strip().strip('"')
    dm = re.match(r'^data:(image/[a-z0-9+.-]+);base64,([\s\S]+)$', s, re.I)
    if dm:
        try:
            raw = base64.b64decode(re.sub(r'\s+', '', dm.group(2)))
        except Exception as e:
            return None, 'dataUrl 解不开：%s' % str(e)[:80]
        if not raw:
            return None, 'dataUrl 图片内容是空的'
        return image_bytes_data_url(raw, dm.group(1), max_side)
    if s.lower().startswith(('http://', 'https://')):
        if load_image_source is None:
            return None, '表情包模块没加载，取不了网络图片'
        try:
            raw, name = load_image_source(s)
        except Exception as e:
            return None, '图片链接打不开：%s' % str(e)[:120]
        ext = Path(str(name or '')).suffix.lower()
        return image_bytes_data_url(raw, mimes.get(ext, ''), max_side)
    try:
        p = Path(s).expanduser()
    except Exception as e:
        return None, '图片路径无效：%s' % str(e)[:80]
    if not p.is_file():
        return None, '图片不存在：%s' % p
    ext = p.suffix.lower()
    if ext not in exts:
        return None, '只支持 PNG/JPG/WebP/GIF/BMP：%s' % p.name
    try:
        raw = p.read_bytes()
    except Exception as e:
        return None, '图片读取失败：%s' % str(e)[:100]
    return image_bytes_data_url(raw, mimes.get(ext, ''), max_side)


def expand_messages(messages: List[dict], image_data_url_fn: Optional[Callable] = None,
                    max_images: int = VISION_MAX_IMAGES,
                    max_turns: int = VISION_KEEP_IMAGE_TURNS) -> List[dict]:
    """把消息上的 images 路径列表展开成多模态 content；只带最近 max_turns 条含图消息。"""
    load = image_data_url_fn or image_data_url
    rows: List[dict] = []
    img_turns = []
    for m in messages or []:
        if not isinstance(m, dict):
            rows.append(m)
            continue
        row = dict(m)
        raw_imgs = row.pop('images', None)
        if row.get('role') == 'user' and isinstance(raw_imgs, list):
            paths = [str(x).strip() for x in raw_imgs
                     if isinstance(x, (str, os.PathLike)) and str(x).strip()]
            if paths:
                img_turns.append((len(rows), paths))
        rows.append(row)
    if not img_turns:
        return rows
    try:
        budget = max(1, int(max_images or VISION_MAX_IMAGES))
    except Exception:
        budget = VISION_MAX_IMAGES
    try:
        keep_turns = max(1, int(max_turns or VISION_KEEP_IMAGE_TURNS))
    except Exception:
        keep_turns = VISION_KEEP_IMAGE_TURNS
    chosen = img_turns[-keep_turns:]
    loaded: Dict[int, List[str]] = {}
    notes: Dict[int, List[str]] = {}
    for idx, paths in reversed(chosen):
        if budget <= 0:
            break
        urls = []
        extra = []
        for p in paths:
            if budget <= 0:
                extra.append('最多只上传 %d 张图片，其余略过' % max_images)
                break
            data_url, err = load(p)
            if err:
                extra.append(err)
                continue
            urls.append(data_url)
            budget -= 1
        if urls:
            loaded[idx] = urls
        if extra:
            notes[idx] = extra
    for idx, urls in loaded.items():
        row = rows[idx]
        text = str(row.get('content') or '')
        if idx in notes:
            text += ('\n' if text else '') + '\n'.join(
                '（图片提示：%s）' % e for e in notes.pop(idx))
        parts = []
        if text.strip():
            parts.append({'type': 'text', 'text': text})
        parts.extend({'type': 'image_url', 'image_url': {'url': u}} for u in urls)
        row['content'] = parts
    for idx, errs in notes.items():
        row = rows[idx]
        text = str(row.get('content') or '')
        row['content'] = text + ('\n' if text else '') + '\n'.join(
            '（图片没读出来：%s）' % e for e in errs)
    return rows
