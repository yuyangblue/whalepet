# -*- coding: utf-8 -*-
"""v234/v247：QQ 插件里的表情包辅助逻辑（识别、图片地址提取、确认门、自动收藏）离线单测。"""
from __future__ import annotations

import importlib.util
import types
from pathlib import Path
from core import approval_policy

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "qq" / "plugin.py"
spec = importlib.util.spec_from_file_location("qq_sticker_under_test", PLUGIN)
qq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qq)


def test_image_urls_from_onebot_segments():
    ev = {"message": [
        {"type": "text", "data": {"text": "看这个"}},
        {"type": "image", "data": {"url": "https://gchat.qpic.cn/a?x=1&amp;y=2", "file": "a.jpg"}},
        {"type": "image", "data": {"file": "base64://AAAA"}},
        {"type": "image", "data": {"url": "not-a-url"}},
    ]}
    urls = qq._image_urls_of(ev)
    assert urls[0] == "https://gchat.qpic.cn/a?x=1&y=2"
    assert "base64://AAAA" in urls
    assert "not-a-url" not in urls


def test_image_urls_from_cq_raw_message():
    ev = {"raw_message": "[CQ:image,file=abc.image,url=https://multimedia.nt.qq.com.cn/x?id=1&amp;rkey=2] 你好"}
    assert qq._image_urls_of(ev) == ["https://multimedia.nt.qq.com.cn/x?id=1&rkey=2"]


def test_sticker_segments_are_labeled_as_stickers():
    # QQ 收藏表情：OneBot/LLBot 把 picElement.picSubType=1 放成 image.data.subType=1
    face_ev = {"message": [{"type": "image", "data": {
        "file": "abc.gif", "subType": "1", "url": "https://gchat.qpic.cn/face.gif"}}]}
    assert qq._text_of(face_ev) == "[表情包]"
    assert qq._image_urls_of(face_ev) == ["https://gchat.qpic.cn/face.gif"]
    items = qq._sticker_items_of(face_ev)
    assert len(items) == 1 and items[0]["sticker"] is True

    # 普通聊天图片不能被当成表情包
    normal_ev = {"message": [{"type": "image", "data": {
        "file": "photo.jpg", "subType": "0", "url": "https://gchat.qpic.cn/photo.jpg"}}]}
    assert qq._text_of(normal_ev) == "[图片]"
    assert qq._sticker_items_of(normal_ev) == []
    assert qq._image_urls_of(normal_ev) == ["https://gchat.qpic.cn/photo.jpg"]


def test_market_face_is_labeled_and_its_url_is_extracted():
    ev = {"message": [{"type": "mface", "data": {
        "summary": "[狗头]", "url": "https://gxh.vip.qq.com/club/item/parcel/item/aa/bb/raw300.gif",
        "emoji_id": "bb", "key": "k"}}]}
    assert qq._text_of(ev) == "[表情包：狗头]"
    assert qq._image_urls_of(ev) == ["https://gxh.vip.qq.com/club/item/parcel/item/aa/bb/raw300.gif"]
    assert qq._sticker_items_of(ev)[0]["summary"] == "狗头"


def test_cq_sticker_forms_are_recognized():
    face = "[CQ:image,file=a.gif,subType=1,url=https://gchat.qpic.cn/a.gif]"
    assert qq._text_of({"raw_message": face}) == "[表情包]"
    assert qq._sticker_items_of({"raw_message": face})[0]["url"] == "https://gchat.qpic.cn/a.gif"
    mface = "[CQ:mface,summary=%5B%E7%8B%97%E5%A4%B4%5D,url=https://gxh.vip.qq.com/x.gif]"
    assert qq._text_of({"raw_message": mface}) == "[表情包：狗头]"
    assert qq._sticker_items_of({"raw_message": mface})[0]["url"] == "https://gxh.vip.qq.com/x.gif"


class _FakeCtx:
    def __init__(self, tmp_path):
        self.cfg = {"readOnly": True, "port": 8720, "api": "http://127.0.0.1:3000",
                    "autoSaveStickers": True,
                    "stickerWebui": "http://127.0.0.1:3080", "stickerToken": ""}
        self.tools = {}
        self.payloads = []
        self.host = types.SimpleNamespace(settings_path=tmp_path / "plugins.json")

    def get_cfg(self):
        return self.cfg

    def set_cfg(self, patch):
        self.cfg.update(patch)

    def register_tool(self, name, desc, schema, fn):
        self.tools[name] = fn

    def on_reply(self, fn):
        pass

    def run_http(self, port, handler):
        self.handler = handler
        return port

    def http_post(self, url, body, headers=None, timeout=10):
        return {"status": "ok", "retcode": 0, "data": {}}

    def to_pet(self, payload):
        self.payloads.append(payload)


def test_received_qq_sticker_is_labeled_and_auto_saved(tmp_path, monkeypatch):
    uploads = []

    class FakeHub:
        @staticmethod
        def load_image_source(url):
            assert url == "https://gxh.vip.qq.com/dog.gif"
            return b"GIF89a", "dog.gif"

        @staticmethod
        def upload_sticker_bytes(buf, filename, meta, conf):
            uploads.append((buf, filename, meta, conf))
            return {"ok": True, "duplicate": False,
                    "item": {"name": meta.get("name") or filename},
                    "message": "存进表情包库了"}

    class SyncThread:
        def __init__(self, target=None, daemon=None, name=None):
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setattr(qq, "_sticker_hub_module", lambda: FakeHub)
    monkeypatch.setattr(qq.threading, "Thread", SyncThread)
    ctx = _FakeCtx(tmp_path)
    qq.setup(ctx)
    body = {
        "post_type": "message", "message_type": "group", "group_id": 100,
        "user_id": 200, "self_id": 300, "message_id": 400, "time": 1700000000,
        "sender": {"card": "群友", "nickname": "群友"},
        "message": [{"type": "mface", "data": {
            "summary": "[狗头]", "url": "https://gxh.vip.qq.com/dog.gif"}}],
    }
    res = ctx.handler("/qq", body, {})
    assert res["ok"] is True and res["autoSticker"] == 1
    assert res["got"] == "[表情包：狗头]"
    assert ctx.payloads and ctx.payloads[-1]["text"] == "[表情包：狗头]"
    assert ctx.payloads[-1]["hasSticker"] is True
    assert len(uploads) == 1
    assert uploads[0][2]["name"] == "狗头"


def test_sticker_tools_are_gated_by_confirm_policy():

    # 插件工具（尤其外发/添加表情）不能进入免确认白名单，也不允许长期记忆授权。
    for name in ("qq_sticker_send", "px_qq_sticker_send", "qq_sticker_add", "px_qq_sticker_add"):
        assert name not in approval_policy.REMEMBERABLE, name
        info = approval_policy.info('plugin_tool', {'name': name})
        assert info['auto'] is False and info['rememberable'] is False, (name, info)


def test_manifest_has_sticker_config_and_new_version():
    import json
    m = json.loads((ROOT / "plugins" / "qq" / "plugin.json").read_text(encoding="utf-8"))
    assert m["version"] == "1.18"
    keys = {c["key"] for c in m["config"]}
    assert {"stickerWebui", "stickerToken", "llbotExe", "autoSaveStickers"} <= keys


def test_sticker_list_tool_and_send_requires_real_id(tmp_path, monkeypatch):
    class FakeHub:
        @staticmethod
        def search_stickers(conf, query="", mood="", limit=40):
            return {"items": [{"id": "s1", "name": "摸鱼", "mood": "fish",
                               "tags": ["摸鱼"], "caption": "先摸一会"}],
                    "total": 1, "moods": ["fish"]}

        @staticmethod
        def list_summary(got, limit=20):
            return "共 1 张：[s1] 摸鱼（心情:fish）"

        @staticmethod
        def pick_sticker(conf, sid="", query="", mood="", return_thumb=False):
            raise AssertionError("没有 id 时不应该真的取图")

    monkeypatch.setattr(qq, "_sticker_hub_module", lambda: FakeHub)
    ctx = _FakeCtx(tmp_path)
    ctx.cfg["readOnly"] = False
    qq.setup(ctx)
    assert "qq_sticker_list" in ctx.tools and "qq_sticker_send" in ctx.tools
    listed = ctx.tools["qq_sticker_list"]({"query": "摸鱼"})
    assert listed["ok"] is True
    assert listed["data"]["items"][0]["id"] == "s1"
    assert "[s1] 摸鱼" in listed["summary"]
    # 不带 id 只返回候选、不发送
    sent = ctx.tools["qq_sticker_send"]({"to": "10001", "query": "摸鱼"})
    assert sent["ok"] is False and "没有发送" in sent["summary"]
    assert sent["data"]["candidates"][0]["id"] == "s1"
