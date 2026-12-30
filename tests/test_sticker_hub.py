# -*- coding: utf-8 -*-
"""v234：LLBot 表情包桥接的离线单测（不真的连 WebUI）。"""
from __future__ import annotations

import base64
import io
import json

import pytest

from integrations import sticker_hub as hub


def _png_bytes(w=4, h=4):
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGBA", (w, h), (80, 140, 220, 255)).save(buf, "PNG")
    return buf.getvalue()


def _gif_bytes():
    from PIL import Image
    frames = [Image.new("RGB", (24, 24), c) for c in [(255, 0, 0), (0, 180, 80)]]
    buf = io.BytesIO()
    frames[0].save(buf, "GIF", save_all=True, append_images=frames[1:], duration=120, loop=0)
    return buf.getvalue()


def test_normalize_tags_and_public_item():
    assert hub.normalize_tags("开心, #摸鱼， 晚安  开心") == ["开心", "摸鱼", "晚安"]
    assert hub.normalize_tags(["a", "", None, "b"]) == ["a", "b"]
    row = hub._public_item({
        "id": "s1", "name": "开心猫", "mood": "happy", "tags": "a,b",
        "size": "123", "useCount": 2, "extra": "x",
    })
    assert row["id"] == "s1"
    assert row["tags"] == ["a", "b"]
    assert row["size"] == 123
    assert "extra" not in row


def test_sniff_mime_and_thumb():
    png = _png_bytes()
    assert hub.sniff_mime(png) == "image/png"
    assert hub.sniff_mime(_gif_bytes()) == "image/gif"
    assert hub.sniff_mime(b"not an image") == ""

    small = hub.thumb_data_url(png, "image/png")
    assert small.startswith("data:image/png;base64,")
    assert base64.b64decode(small.split(",", 1)[1]) == png

    # 超过缩略图预算的图会被压小，并且仍是可解码的 data URL
    from PIL import Image
    import os
    big = os.urandom(0)  # 占位，下面用噪声图保证体积
    arr = bytearray()
    buf = io.BytesIO()
    im = Image.frombytes("RGB", (480, 360), os.urandom(480 * 360 * 3))
    im.save(buf, "PNG")
    big = buf.getvalue()
    assert len(big) > hub.THUMB_BUDGET
    thumb = hub.thumb_data_url(big, "image/png")
    assert thumb.startswith("data:image/")
    assert len(thumb) < len(big) * 2
    raw = base64.b64decode(thumb.split(",", 1)[1])
    Image.open(io.BytesIO(raw)).verify()


def test_load_image_source_data_url_and_local(tmp_path):
    png = _png_bytes()
    data_url = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    buf, name = hub.load_image_source(data_url)
    assert buf == png and name == "sticker.png"

    p = tmp_path / "miaoda.gif"
    p.write_bytes(_gif_bytes())
    buf2, name2 = hub.load_image_source(str(p))
    assert buf2[:6] == b"GIF89a"
    assert name2 == "miaoda.gif"

    with pytest.raises(hub.StickerError):
        hub.load_image_source(str(tmp_path / "missing.png"))
    bad = tmp_path / "a.txt"
    bad.write_text("hello")
    with pytest.raises(hub.StickerError):
        hub.load_image_source(str(bad))


def test_search_expands_chinese_mood_and_falls_back(monkeypatch):
    calls = []

    def fake_list(conf=None, q="", mood="", limit=60):
        calls.append((q, mood))
        if q and "happy" in q:
            return {"items": [{"id": "h1", "name": "开心猫", "mood": "happy"}], "total": 1, "moods": ["happy"]}
        return {"items": [], "total": 0, "moods": ["happy"], "untagged": 0}

    monkeypatch.setattr(hub, "list_stickers", fake_list)
    got = hub.search_stickers({}, query="开心", limit=10)
    assert got["items"][0]["id"] == "h1"
    assert calls and "happy" in calls[0][0]


def test_pick_sticker_reports_empty_library_and_picks(monkeypatch):
    monkeypatch.setattr(hub, "search_stickers", lambda *a, **k: {
        "items": [], "total": 0, "moods": []})
    with pytest.raises(hub.StickerError) as ei:
        hub.pick_sticker({}, query="开心")
    assert "还是空的" in str(ei.value)

    monkeypatch.setattr(hub, "search_stickers", lambda *a, **k: {
        "items": [{"id": "s9", "name": "摸鱼", "mood": "fish"}], "total": 1, "moods": ["fish"]})
    monkeypatch.setattr(hub, "get_sticker_bytes", lambda sid, conf=None: (_png_bytes(), "image/png"))
    got = hub.pick_sticker({}, query="摸鱼", return_thumb=True)
    assert got["meta"]["name"] == "摸鱼"
    assert got["thumb"].startswith("data:image/png;base64,")


def test_upload_payload_and_duplicate(monkeypatch):
    seen = {}

    def fake_request(method, path, conf=None, query=None, body=None, raw=False, timeout=8):
        assert method == "POST" and path == "/api/stickers/upload"
        seen.update(body)
        if seen.get("name") == "已存在":
            return {"success": True, "data": {"added": [], "duplicates": 1, "errors": []}}
        return {"success": True, "data": {"added": [{
            "id": "new1", "name": body["name"], "mood": body["mood"],
            "tags": body["tags"], "size": 10}], "duplicates": 0, "errors": []}}

    monkeypatch.setattr(hub, "_request", fake_request)
    monkeypatch.setattr(hub, "list_stickers", lambda *a, **k: {"items": [], "total": 0, "moods": []})
    res = hub.upload_sticker_bytes(_png_bytes(), "猫猫.png", {
        "mood": "happy", "tags": "开心,猫", "caption": "好耶", "scene": "聊天"}, {})
    assert res["ok"] and not res["duplicate"]
    assert res["item"]["id"] == "new1"
    assert seen["name"] == "猫猫"
    assert seen["mood"] == "happy"
    assert seen["tags"] == ["开心", "猫"]
    assert seen["dataUrl"].startswith("data:image/png;base64,")

    dup = hub.upload_sticker_bytes(_png_bytes(), "x.png", {"name": "已存在"}, {})
    assert dup["ok"] and dup["duplicate"]

    with pytest.raises(hub.StickerError):
        hub.upload_sticker_bytes(b"plain text", "x.txt", {}, {})


def test_list_summary_mentions_empty_or_items():
    assert "还是空的" in hub.list_summary({"items": [], "total": 0})
    s = hub.list_summary({"items": [{"id": "a1", "name": "摸鱼", "mood": "fish",
                                    "tags": ["摸鱼"], "caption": "先摸一会"}], "total": 1})
    assert "[a1] 摸鱼" in s and "心情:fish" in s and "共 1 张" in s
