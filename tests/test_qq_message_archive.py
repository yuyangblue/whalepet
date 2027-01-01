# -*- coding: utf-8 -*-
"""v282 实现清单 #12：QQ 实时消息本地留档与回退。"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "qq" / "plugin.py"
spec = importlib.util.spec_from_file_location("qq_archive_under_test", PLUGIN)
qq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qq)


def _rec(kind, peer, sender, msg_id, text, media=None, ts=1700000000):
    return {
        "time": ts, "kind": kind, "peerId": peer, "peerName": peer,
        "senderId": sender, "senderName": sender, "msgId": msg_id,
        "text": text, "media": media or [],
    }


def test_archive_filters_dedupes_limits_and_persists(tmp_path):
    path = tmp_path / "qq_messages.jsonl"
    archive = qq.QQMessageArchive(path, max_records=3)
    assert archive.append(_rec("group", "100", "甲", "m1", "第一条", [
        {"url": "https://gchat.qpic.cn/a.jpg", "type": "image"},
        {"url": "base64://not-persisted", "type": "image"},
    ]))
    assert archive.append(_rec("group", "100", "甲", "m1", "重复消息")) is False
    assert archive.append(_rec("private", "200", "乙", "p1", "私聊消息", ts=1700000001))
    assert archive.append(_rec("group", "100", "丙", "m2", "[图片]", [
        {"url": "https://gchat.qpic.cn/b.gif", "type": "image", "sticker": True}
    ], ts=1700000002))
    assert archive.append(_rec("group", "100", "丁", "m3", "最新一条", [
        {"url": "https://gchat.qpic.cn/c.png", "type": "image"}
    ], ts=1700000003))

    group_rows = archive.recent("group", "100", 10)
    assert [x["msgId"] for x in group_rows] == ["m2", "m3"]
    assert group_rows[0]["media"][0]["sticker"] is True
    assert archive.recent("private", "200", 10)[0]["text"] == "私聊消息"
    assert archive.latest_media()["url"] == "https://gchat.qpic.cn/c.png"
    assert all("base64://" not in x["url"] for x in group_rows[1]["media"])

    reloaded = qq.QQMessageArchive(path, max_records=3)
    assert reloaded.count() == 3
    assert [x["msgId"] for x in reloaded.recent("group", "100", 10)] == ["m2", "m3"]
    assert reloaded.latest_media()["peerId"] == "100"
    assert any("最新一条" in line for line in qq.QQMessageArchive.format_lines(group_rows))


def test_history_and_sticker_tools_use_archive_fallback():
    src = PLUGIN.read_text(encoding="utf-8")
    assert "message_archive.recent(kind, cid, n)" in src
    assert "message_archive.latest_media()" in src
    assert "本地实时留档" in src
    assert "协议端历史读不到" in src
    assert "本地 QQ 实时留档" in src

    import json
    manifest = json.loads((ROOT / "plugins" / "qq" / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["version"] == "1.17"


class _Ctx:
    def __init__(self, tmp_path):
        import types
        self.cfg = {"readOnly": True, "port": 8720, "api": "http://127.0.0.1:3000",
                    "autoSaveStickers": False}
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


def test_realtime_message_archive_feeds_history_and_sticker(tmp_path, monkeypatch):
    body = {
        "post_type": "message", "message_type": "group", "group_id": 100,
        "user_id": 200, "self_id": 300, "message_id": 400, "time": 1700000000,
        "sender": {"card": "群友", "nickname": "群友"},
        "message": [
            {"type": "text", "data": {"text": "看这张"}},
            {"type": "image", "data": {"url": "https://gchat.qpic.cn/live.png"}},
        ],
    }
    ctx = _Ctx(tmp_path)
    qq.setup(ctx)
    assert ctx.handler("/qq", body, {})["ok"] is True
    history = ctx.tools["qq_history"]({"kind": "group", "id": "100", "count": 10})
    assert history["ok"] is True
    assert "本地实时留档" in history["summary"]
    assert "看这张" in history["summary"]

    uploads = []

    class FakeHub:
        @staticmethod
        def load_image_source(url):
            assert url == "https://gchat.qpic.cn/live.png"
            return b"PNG", "live.png"

        @staticmethod
        def upload_sticker_bytes(buf, filename, meta, conf):
            uploads.append((filename, meta))
            return {"ok": True, "item": {"name": meta.get("name") or filename}, "message": "存进表情包库了"}

    monkeypatch.setattr(qq, "_sticker_hub_module", lambda: FakeHub)
    ctx2 = _Ctx(tmp_path)
    qq.setup(ctx2)
    saved = ctx2.tools["qq_sticker_add"]({})
    assert saved["ok"] is True
    assert "本地 QQ 实时留档" in saved["summary"]
    assert uploads and uploads[0][0] == "live.png"
