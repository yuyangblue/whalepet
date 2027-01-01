# -*- coding: utf-8 -*-
"""LLBot 表情包插件桥接（v234）。

只通过 LLBot WebUI 的 /api/stickers/* 接口读写表情包库：
  · 鉴权请求头 X-Webui-Token 是 llbot/data/webui_token.txt 内容的 SHA-256 小写十六进制；
  · 列表/取图/上传都在这里，聊天 UI、Agent 工具和 QQ 插件共用同一份实现；
  · 口令或地址优先从环境变量 / QQ 插件配置取，找不到再自动在常见安装位置找 token 文件。
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_WEBUI = "http://127.0.0.1:3080"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
MAX_BYTES = 10 * 1024 * 1024
THUMB_BUDGET = 32 * 1024
# v240：聊天消息里的 dataUrl 上限 180000 字符，128KB 原图 base64 约 174.8k，正好不截断
FULL_DATA_BUDGET = 128 * 1024
ANIM_BUDGET = FULL_DATA_BUDGET

# 模型/用户常用中文心情，补上插件里常见的英文标签一起搜
MOOD_ALIASES = {
    "开心": ["happy", "joy", "smile", "笑", "高兴"],
    "高兴": ["happy", "joy", "smile", "开心"],
    "笑": ["happy", "smile", "laugh", "哈哈"],
    "哈哈": ["laugh", "happy", "笑"],
    "难过": ["sad", "cry", "哭", "委屈"],
    "伤心": ["sad", "cry", "哭"],
    "哭": ["cry", "sad", "流泪"],
    "委屈": ["sad", "wronged", "cry"],
    "生气": ["angry", "mad", "怒"],
    "气": ["angry", "mad", "huff"],
    "无语": ["speechless", "..."],
    "尴尬": ["awkward", "embarrass", "汗"],
    "困": ["sleepy", "tired", "sleep", "睡"],
    "累": ["tired", "sleepy", "累"],
    "晚安": ["sleep", "night", "晚安"],
    "早安": ["morning", "早安"],
    "加油": ["cheer", "fighting", "鼓励", "奋斗"],
    "鼓励": ["cheer", "fighting", "加油"],
    "谢谢": ["thanks", "thank", "感谢"],
    "感谢": ["thanks", "thank", "谢谢"],
    "疑惑": ["confused", "question", "?"],
    "问号": ["question", "?", "confused"],
    "摸鱼": ["fish", "lazy", "摸鱼"],
    "得意": ["smug", "proud", "得意"],
    "害羞": ["shy", "blush", "害羞"],
    "惊讶": ["surprised", "shock", "惊"],
    "喜欢": ["love", "heart", "喜欢"],
    "爱你": ["love", "heart", "比心"],
    "比心": ["love", "heart", "比心"],
    "无语子": ["speechless"],
    "发呆": ["blank", "idle", "呆"],
    "吃瓜": ["melon", "popcorn", "瓜"],
    "赞": ["thumbs", "good", "赞"],
    "好的": ["ok", "好的"],
    "收到": ["roger", "ok", "收到"],
    "晚安啦": ["sleep", "night"],
}


class StickerError(Exception):
    """带人话说明的表情包调用错误。"""


def _conf(conf):
    return conf if isinstance(conf, dict) else {}


def webui_base(conf=None):
    c = _conf(conf)
    raw = str(os.environ.get("WHALEPET_LLBOT_WEBUI") or c.get("stickerWebui") or c.get("webui") or DEFAULT_WEBUI).strip()
    raw = raw.rstrip("/")
    if raw.endswith("/api"):
        raw = raw[:-4]
    if not re.match(r"^https?://", raw, re.I):
        raw = "http://" + raw
    return raw


def _hash_token(raw):
    s = str(raw or "").strip()
    if not s:
        return ""
    # 用户如果直接粘了 64 位十六进制，可能是已经算好的头，也可能是 token 本身；按已算好的放行
    if re.fullmatch(r"[0-9a-fA-F]{64}", s):
        return s.lower()
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _app_roots():
    roots = []
    try:
        if getattr(sys, "frozen", False):
            roots.append(Path(sys.executable).resolve().parent)
        else:
            roots.append(Path(__file__).resolve().parent.parent)
    except Exception:
        pass
    try:
        roots.append(Path.cwd())
    except Exception:
        pass
    return roots


def _candidate_token_files(conf=None):
    """按优先级列出可能放着 LLBot webui_token.txt 的位置。"""
    seen = set()

    def push(p):
        try:
            key = str(Path(p).resolve()).lower()
        except Exception:
            key = str(p).lower()
        if key in seen:
            return None
        seen.add(key)
        return Path(p)

    env_file = os.environ.get("WHALEPET_LLBOT_TOKEN_FILE") or os.environ.get("LLBOT_TOKEN_FILE")
    if env_file:
        p = push(env_file)
        if p is not None:
            yield p

    # 已配置的 LLBot 程序路径（LuckyLillia.exe / LLBot.exe / NapCat）优先推导
    exe_raw = str(_conf(conf).get("llbotExe") or os.environ.get("WHALEPET_LLBOT_EXE") or "").strip().strip('"')
    if exe_raw.lower().endswith(".lnk"):
        try:
            from integrations import qq_hub as _qq_hub
            exe_raw = _qq_hub._llbot_target(exe_raw) or exe_raw
        except Exception:
            pass
    if exe_raw:
        try:
            exe_dir = Path(exe_raw).expanduser().resolve().parent
        except Exception:
            exe_dir = None
        if exe_dir is not None:
            for rel in (
                ("bin", "llbot", "data", "webui_token.txt"),
                ("llbot", "data", "webui_token.txt"),
                ("data", "webui_token.txt"),
                ("webui_token.txt",),
            ):
                p = push(exe_dir.joinpath(*rel))
                if p is not None:
                    yield p

    rels = [
        ("webui_token.txt",),
        ("data", "webui_token.txt"),
        ("qq-agent", "LuckyLillia-Desktop", "bin", "llbot", "data", "webui_token.txt"),
        ("LuckyLillia-Desktop", "bin", "llbot", "data", "webui_token.txt"),
        ("llbot", "data", "webui_token.txt"),
    ]
    for k in ("WHALEPET_LLBOT_DATA", "LLBOT_DATA_DIR", "LLBOT_DATA", "LLBOT_DATA_PATH"):
        v = os.environ.get(k)
        if not v:
            continue
        base = Path(v)
        for rel in (("webui_token.txt",), ("data", "webui_token.txt")):
            p = push(base.joinpath(*rel))
            if p is not None:
                yield p

    roots = []
    for r in _app_roots():
        roots.extend([r, r.parent, r.parent.parent, r.parent.parent.parent])
    home = Path.home()
    roots.extend([home, home / "开发", home / "开发" / "qq-agent", home / "qq-agent", home / "LuckyLillia-Desktop"])
    for r in roots:
        for rel in rels:
            p = push(r.joinpath(*rel))
            if p is not None:
                yield p


def resolve_token(conf=None):
    """返回 (webui 鉴权头, 错误说明)。"""
    c = _conf(conf)
    raw = str(c.get("stickerToken") or os.environ.get("WHALEPET_LLBOT_TOKEN") or "").strip()
    if raw:
        return _hash_token(raw), ""
    for f in _candidate_token_files(c):
        try:
            if f.is_file():
                t = f.read_text(encoding="utf-8-sig").strip()
                if t:
                    return _hash_token(t), ""
        except Exception:
            continue
    return "", ("读不到 LLBot 的表情包口令：在 QQ 插件配置里填「表情包 WebUI 口令」"
                "（内容就是 llbot\\data\\webui_token.txt 里的那串；留空时会自动找常见安装位置）")


def _request(method, path, conf=None, query=None, body=None, raw=False, timeout=8):
    base = webui_base(conf)
    url = base + path
    if query:
        qs = urllib.parse.urlencode({k: v for k, v in query.items() if v not in (None, "")})
        if qs:
            url += "?" + qs
    headers = {"Accept": "application/json, image/*"}
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    if path.startswith("/api/"):
        token, err = resolve_token(conf)
        if not token:
            raise StickerError(err)
        headers["X-Webui-Token"] = token
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload = r.read(MAX_BYTES * 2)
            ctype = r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        msg = ""
        try:
            msg = e.read(800).decode("utf-8", "replace")
            j = json.loads(msg)
            msg = str(j.get("error") or j.get("message") or msg)
        except Exception:
            pass
        if e.code in (401, 403):
            msg = ("LLBot 表情包接口鉴权失败：请在 QQ 插件里把「表情包 WebUI 口令」填成 "
                   "llbot\\data\\webui_token.txt 的内容（口令可能重开 LLBot 后变了）")
        raise StickerError("LLBot 表情包接口返回 %s：%s" % (e.code, str(msg)[:160]))
    except urllib.error.URLError as e:
        raise StickerError("连不上 LLBot 表情包接口（%s）：确认 LLBot 已启动且表情包插件已启用（%s）"
                           % (base, str(getattr(e, "reason", e))[:80]))
    except StickerError:
        raise
    except Exception as e:
        raise StickerError("表情包接口出错：%s" % str(e)[:120])
    if raw:
        return payload, ctype
    try:
        j = json.loads(payload.decode("utf-8", "replace"))
    except Exception:
        raise StickerError("表情包接口返回看不懂（可能地址指到了别的服务）")
    if isinstance(j, dict) and j.get("success") is False:
        raise StickerError(str(j.get("error") or j.get("message") or "表情包插件拒绝了这次请求")[:160])
    return j


def sniff_mime(buf):
    b = bytes(buf or b"")
    if b.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if b.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if b[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    return ""


def normalize_tags(tags):
    if isinstance(tags, str):
        parts = [x for x in re.split(r"[,，、#\s]+", tags) if x]
    elif isinstance(tags, (list, tuple)):
        parts = [str(x) for x in tags if x is not None and str(x).strip()]
    else:
        parts = []
    out = []
    for p in parts:
        p = p.strip().lstrip("#").strip()[:16]
        if p and p not in out:
            out.append(p)
        if len(out) >= 8:
            break
    return out


def _public_item(it):
    it = it if isinstance(it, dict) else {}
    tags = it.get("tags")
    if isinstance(tags, str):
        tags = normalize_tags(tags)
    if not isinstance(tags, list):
        tags = []
    try:
        size = int(it.get("size") or 0)
    except Exception:
        size = 0
    return {
        "id": str(it.get("id") or "")[:40],
        "name": str(it.get("name") or "表情包")[:40],
        "mood": str(it.get("mood") or "")[:24],
        "tags": [str(x)[:16] for x in tags][:8],
        "caption": str(it.get("caption") or "")[:120],
        "scene": str(it.get("scene") or "")[:40],
        "category": str(it.get("category") or "")[:24],
        "mime": str(it.get("mime") or "")[:40],
        "size": size,
        "useCount": int(it.get("useCount") or 0),
        "createdAt": it.get("createdAt") or 0,
    }


def list_stickers(conf=None, q="", mood="", limit=60):
    q = str(q or "").strip()[:60]
    mood = str(mood or "").strip()[:24]
    params = {}
    if q:
        params["q"] = q
    if mood:
        params["mood"] = mood
    j = _request("GET", "/api/stickers/list", conf, query=params or None)
    data = j.get("data") if isinstance(j, dict) else {}
    data = data if isinstance(data, dict) else {}
    items = data.get("items") if isinstance(data.get("items"), list) else []
    rows = [_public_item(x) for x in items if isinstance(x, dict)]
    try:
        total = int(data.get("total") or len(rows))
    except Exception:
        total = len(rows)
    moods = data.get("moods") if isinstance(data.get("moods"), list) else []
    try:
        lim = max(1, min(200, int(limit or 60)))
    except Exception:
        lim = 60
    return {
        "items": rows[:lim],
        "total": total,
        "moods": [str(x)[:24] for x in moods][:30],
        "untagged": int(data.get("untaggedCount") or 0),
    }


def get_sticker_bytes(sid, conf=None):
    sid = str(sid or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", sid):
        raise StickerError("表情包 id 看着不对：%s" % sid[:40])
    raw, ctype = _request("GET", "/api/stickers/file/" + urllib.parse.quote(sid),
                          conf, raw=True, timeout=14)
    raw = bytes(raw or b"")
    if not raw:
        raise StickerError("表情包文件是空的（可能已被删掉）")
    if len(raw) > MAX_BYTES:
        raise StickerError("表情包文件超过 10 MB，发不出去")
    mime = sniff_mime(raw) or str(ctype or "").split(";")[0].strip() or "image/png"
    if not mime.startswith("image/"):
        raise StickerError("表情包文件不是图片")
    return raw, mime


def _data_url(mime, raw):
    return "data:%s;base64,%s" % (mime, base64.b64encode(bytes(raw)).decode("ascii"))


def thumb_data_url(raw, mime, anim_budget=ANIM_BUDGET, budget=THUMB_BUDGET):
    """给聊天/选择面板用的 data URL：小 GIF 保留动画，大图压成小缩略图。"""
    raw = bytes(raw or b"")
    mime = sniff_mime(raw) or str(mime or "image/png")
    if not raw:
        return ""
    if mime == "image/gif" and len(raw) <= anim_budget:
        return _data_url(mime, raw)
    if len(raw) <= budget:
        return _data_url(mime, raw)
    try:
        from PIL import Image
    except Exception:
        return _data_url(mime, raw) if len(raw) <= FULL_DATA_BUDGET else ""
    try:
        im = Image.open(io.BytesIO(raw))
        im.seek(0)
        has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
        frame = im.convert("RGBA" if has_alpha else "RGB")
        frame.thumbnail((224, 224))
        out = io.BytesIO()
        if has_alpha:
            frame.save(out, "PNG", optimize=True)
            out_mime = "image/png"
        else:
            frame.save(out, "JPEG", quality=82, optimize=True)
            out_mime = "image/jpeg"
        b = out.getvalue()
        if len(b) > budget:
            frame.thumbnail((144, 144))
            out = io.BytesIO()
            frame.convert("RGB").save(out, "JPEG", quality=70, optimize=True)
            b = out.getvalue()
            out_mime = "image/jpeg"
        if len(b) > 50 * 1024:
            out = io.BytesIO()
            frame.thumbnail((112, 112))
            frame.convert("RGB").save(out, "JPEG", quality=62, optimize=True)
            b = out.getvalue()
            out_mime = "image/jpeg"
        return _data_url(out_mime, b)
    except Exception:
        return _data_url(mime, raw) if len(raw) <= FULL_DATA_BUDGET else ""


def load_image_source(source, timeout=14):
    """把 dataUrl / base64:// / http(s) URL / 本地路径 读成 (bytes, filename)。"""
    s = str(source or "").strip().strip('"').strip("'")
    if not s:
        raise StickerError("没给图片：请给本地路径、图片链接或 dataUrl")
    m = re.match(r"^data:image/[a-z0-9+.-]+;base64,([\s\S]+)$", s, re.I)
    if m:
        try:
            buf = base64.b64decode(re.sub(r"\s+", "", m.group(1)))
        except Exception:
            raise StickerError("dataUrl 解不开")
        if not buf:
            raise StickerError("图片内容是空的")
        return buf, "sticker.png"
    if s.startswith("base64://"):
        try:
            buf = base64.b64decode(re.sub(r"\s+", "", s[9:]))
        except Exception:
            raise StickerError("base64 图片解不开")
        if not buf:
            raise StickerError("图片内容是空的")
        return buf, "sticker.png"
    if re.match(r"^https?://", s, re.I):
        req = urllib.request.Request(s, headers={
            "User-Agent": UA,
            "Accept": "image/avif,image/webp,image/png,image/*,*/*;q=0.8",
            "Referer": "https://qzone.qq.com/",
        })
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                buf = r.read(MAX_BYTES + 1)
                ctype = r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            raise StickerError("图片链接打不开（HTTP %s）" % e.code)
        except Exception as e:
            raise StickerError("图片链接打不开：%s" % str(e)[:100])
        if len(buf) > MAX_BYTES:
            raise StickerError("图片超过 10 MB，存不进表情包库")
        if not sniff_mime(buf):
            raise StickerError("链接返回的不是 PNG / JPG / GIF / WebP%s"
                               % (("（%s）" % ctype[:40]) if ctype else ""))
        name = urllib.parse.unquote(Path(urllib.parse.urlparse(s).path).name) or "sticker"
        if "." not in name:
            name += ".png"
        return buf, name[:80]
    p = Path(os.path.expandvars(os.path.expanduser(s)))
    if not p.is_file():
        raise StickerError("找不到图片文件：%s" % str(s)[:100])
    try:
        if p.stat().st_size > MAX_BYTES:
            raise StickerError("图片超过 10 MB，存不进表情包库")
        buf = p.read_bytes()
    except StickerError:
        raise
    except Exception as e:
        raise StickerError("读不了这张图：%s" % str(e)[:100])
    if not sniff_mime(buf):
        raise StickerError("只支持 PNG / JPG / GIF / WebP 图片：%s" % p.name[:60])
    return buf, p.name


def upload_sticker_bytes(buf, filename, meta=None, conf=None):
    """上传一张图到 LLBot 表情包库。返回 {ok, duplicate, item, message}。"""
    buf = bytes(buf or b"")
    if not buf:
        raise StickerError("图片内容是空的")
    if len(buf) > MAX_BYTES:
        raise StickerError("图片超过 10 MB，表情包插件存不下")
    mime = sniff_mime(buf)
    if not mime:
        raise StickerError("只支持 PNG / JPG / GIF / WebP 图片")
    m = _conf(meta)
    filename = str(filename or "sticker.png").strip()[:120] or "sticker.png"
    if "." not in filename:
        ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp"}.get(mime, ".png")
        filename += ext
    name = str(m.get("name") or "").strip()[:40]
    if not name:
        name = Path(filename).stem[:40] or "新表情"
    payload = {
        "name": name,
        "filename": filename,
        "dataUrl": _data_url(mime, buf),
        "mood": str(m.get("mood") or "").strip()[:24],
        "tags": normalize_tags(m.get("tags")),
        "caption": str(m.get("caption") or "").strip()[:120],
        "scene": str(m.get("scene") or "").strip()[:40],
        "category": str(m.get("category") or "").strip()[:24],
    }
    j = _request("POST", "/api/stickers/upload", conf, body=payload, timeout=24)
    data = j.get("data") if isinstance(j, dict) else {}
    data = data if isinstance(data, dict) else {}
    added = data.get("added") if isinstance(data.get("added"), list) else []
    errors = data.get("errors") if isinstance(data.get("errors"), list) else []
    try:
        dups = int(data.get("duplicates") or 0)
    except Exception:
        dups = 0
    if added:
        return {"ok": True, "duplicate": False, "item": _public_item(added[0]),
                "message": "存进表情包库了：%s" % _public_item(added[0]).get("name")}
    if dups:
        item = {"id": "", "name": name, "mood": payload["mood"], "tags": payload["tags"],
                "caption": payload["caption"], "scene": payload["scene"], "category": payload["category"]}
        try:
            got = list_stickers(conf, q=name, limit=8)
            for it in got.get("items") or []:
                if it.get("name") == name:
                    item = it
                    break
        except StickerError:
            pass
        return {"ok": True, "duplicate": True, "item": item,
                "message": "表情包库里已经有这张「%s」了" % (item.get("name") or name)}
    if errors:
        raise StickerError("表情包插件没收下：%s" % str(errors[0])[:120])
    raise StickerError("表情包插件没有返回保存结果")


def _expand_mood_terms(text):
    s = str(text or "").strip()
    if not s:
        return ""
    extra = []
    for k, vals in MOOD_ALIASES.items():
        if k in s:
            extra.extend(vals)
    if not extra:
        return s
    seen = []
    for tok in (s + " " + " ".join(extra)).split():
        if tok and tok not in seen:
            seen.append(tok)
    return " ".join(seen)


def search_stickers(conf=None, query="", mood="", limit=40):
    """带中文心情别名扩展的搜索；依次放宽条件，避免一个不认识的词就搜不到。"""
    q0 = str(query or "").strip()
    m0 = str(mood or "").strip()
    tries = []
    if q0:
        tries.append((_expand_mood_terms(q0 + (" " + m0 if m0 else "")), ""))
        if m0:
            tries.append((_expand_mood_terms(q0), ""))
        tries.append((q0, ""))
    if m0:
        tries.append((_expand_mood_terms(m0), ""))
        tries.append(("", m0))
    if not tries:
        tries.append(("", ""))
    last = {"items": [], "total": 0, "moods": [], "untagged": 0}
    for q, mood in tries:
        got = list_stickers(conf, q=q, mood=mood, limit=limit)
        last = got
        if got.get("items"):
            return got
    return last


def pick_sticker(conf=None, sid="", query="", mood="", return_thumb=False):
    """选一张表情包：给 id 就按 id（且必须在库里真实存在），否则按词/心情搜第一张。返回 bytes 等。"""
    sid = str(sid or "").strip()
    if sid:
        meta = None
        listed = None
        try:
            listed = list_stickers(conf, limit=200).get("items") or []
        except StickerError:
            listed = None
        if listed is not None:
            for it in listed:
                if it.get("id") == sid:
                    meta = it
                    break
            if not meta:
                raise StickerError(
                    "表情包库里没有 id=%s 的图，不能发不存在的表情；先用 px_qq_sticker_list 查库里真实存在的 id" % sid[:40])
        raw, mime = get_sticker_bytes(sid, conf)
        if meta is None:
            meta = {"id": sid, "name": "表情包", "mood": "", "tags": [], "caption": "", "scene": ""}
        res = {"meta": meta, "bytes": raw, "mime": mime}
        if return_thumb:
            res["thumb"] = thumb_data_url(raw, mime)
        return res
    got = search_stickers(conf, query=query, mood=mood, limit=30)
    items = got.get("items") or []
    if not items:
        hint = []
        moods = [m for m in (got.get("moods") or []) if m][:8]
        if moods:
            hint.append("库里的心情有：" + "、".join(moods))
        if got.get("total"):
            hint.append("库里有 %d 张，可以换个说法或先用 px_qq_sticker_list 看看" % int(got.get("total") or 0))
        else:
            hint.append("表情包库还是空的，先在聊天输入框点表情→「＋ 存表情」，或让我把图片存进去")
        raise StickerError("没找到" + (("「%s」的" % (query or mood or "")) if (query or mood) else "") +
                           "表情包；" + "；".join(hint))
    picked = items[0]
    raw, mime = get_sticker_bytes(picked.get("id"), conf)
    res = {"meta": picked, "bytes": raw, "mime": mime}
    if return_thumb:
        res["thumb"] = thumb_data_url(raw, mime)
    return res


def list_summary(got, limit=20):
    """给模型/工具结果看的简短清单。"""
    got = got if isinstance(got, dict) else {}
    items = got.get("items") or []
    if not items:
        if got.get("total"):
            return "表情包库共 %d 张，但没有匹配的" % int(got.get("total") or 0)
        return "表情包库还是空的"
    rows = []
    for it in items[:max(1, int(limit or 20))]:
        bits = []
        if it.get("mood"):
            bits.append("心情:" + str(it["mood"]))
        if it.get("tags"):
            bits.append("标签:" + "/".join(it["tags"][:4]))
        if it.get("caption"):
            bits.append("配字:" + str(it["caption"])[:30])
        if it.get("scene"):
            bits.append("场景:" + str(it["scene"])[:20])
        rows.append("[%s] %s%s" % (it.get("id") or "?", it.get("name") or "表情包",
                                   ("（%s）" % "；".join(bits)) if bits else ""))
    more = ""
    if len(items) > len(rows):
        more = "；还有 %d 张没列" % (len(items) - len(rows))
    return "共 %d 张，匹配 %d 张%s：\n%s" % (
        int(got.get("total") or len(items)), len(items), more, "\n".join(rows))
