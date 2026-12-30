# -*- coding: utf-8 -*-
import json

from chat.chat_hub import ChatHub

from chat.chat_store import ChatStore

def _body(result):
    return json.loads(result[2].decode("utf-8"))


def test_chat_hub_is_read_only_and_pages_real_chat_store(tmp_path):
    store = ChatStore(tmp_path / "chat.db")
    assert store.append([
        {
            "id": "c1", "role": "user", "text": "第一题",
            "at": "2026-12-28T10:00:00",
            "files": [{"name": "作业.pdf", "path": r"C:\private\作业.pdf", "kb": 12, "kind": "pdf"}],
        },
        {
            "id": "c2", "role": "pet", "text": "我看看",
            "at": "2026-12-28T10:00:05",
            "sticker": {"id": "s1", "name": "点头", "mood": "happy", "thumb": "large-thumb"},
        },
        {
            "id": "c3", "role": "user", "text": "概率论这题不会",
            "at": "2026-12-28T10:01:00",
            "image": {"src": "data:image/png;base64,AAAA", "caption": "草稿"},
        },
    ])["added"] == 3
    store.close()

    hub = ChatHub(tmp_path, "secret")
    auth = {"X-Study-Token": "secret"}

    assert hub.handle("GET", "/api/chat/messages")[0] == 401
    assert _body(hub.handle(
        "GET", "/api/chat/count", headers=auth)) == {"ok": True, "n": 3}

    status, ctype, body = hub.handle(
        "GET", "/api/chat/messages", headers=auth,
        query={"limit": "2"})
    page = _body((status, ctype, body))
    assert status == 200 and page["hasMore"] is True and page["oldest"] == "c2"
    assert [row["id"] for row in page["rows"]] == ["c2", "c3"]
    assert page["rows"][0]["sticker"]["name"] == "点头"
    assert "thumb" not in page["rows"][0]["sticker"]
    assert page["rows"][1]["hasImage"] is True
    assert page["rows"][1]["imageCaption"] == "草稿"
    assert "src" not in page["rows"][1]

    first_status, _, first_body = hub.handle(
        "GET", "/api/chat/messages", headers=auth,
        query={"limit": "2", "before_id": "c2"})
    first = _body((first_status, None, first_body))
    assert first_status == 200 and [row["id"] for row in first["rows"]] == ["c1"]
    assert first["rows"][0]["files"][0]["name"] == "作业.pdf"
    assert "path" not in first["rows"][0]["files"][0]

    status, _, search_body = hub.handle(
        "GET", "/api/chat/search", headers=auth, query={"q": "概率"})
    searched = _body((status, None, search_body))
    assert status == 200 and searched["n"] == 1 and searched["rows"][0]["id"] == "c3"

    assert hub.handle("GET", "/api/chat/search", headers=auth, query={"q": ""})[0] == 400
    assert hub.handle("POST", "/api/chat/messages", headers=auth)[0] == 405
    assert hub.handle("GET", "/api/chat/nope", headers=auth)[0] == 404
