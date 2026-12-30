# -*- coding: utf-8 -*-
"""v240：表情包/图片元数据必须跟着聊天原文落库，回看历史不能只剩空气泡。"""
import json
from chat import chat_store



def test_sticker_and_image_survive_history(tmp_path):
    db = chat_store.ChatStore(tmp_path / "chat.db")
    thumb = "data:image/png;base64," + "A" * 200
    res = db.append([{
        "id": "m1", "role": "pet", "text": "[表情包：开心猫]",
        "at": "2026-12-20T20:30:00", "sticker": {
            "id": "s1", "name": "开心猫", "mood": "happy",
            "tags": ["开心"], "thumb": thumb,
        },
    }, {
        "id": "m2", "role": "pet", "text": "[图片]",
        "at": "2026-12-20T20:31:00", "image": {
            "src": thumb, "caption": "测试图",
        },
    }])
    assert res["ok"] and res["added"] == 2
    rows = {r["id"]: r for r in db.page(10)["rows"]}
    assert rows["m1"]["text"] == "[表情包：开心猫]"
    assert rows["m1"]["sticker"]["id"] == "s1"
    assert rows["m1"]["sticker"]["name"] == "开心猫"
    assert rows["m1"]["sticker"]["thumb"] == thumb
    assert rows["m2"]["image"]["src"] == thumb
    assert rows["m2"]["image"]["caption"] == "测试图"
    db.close()

    # 重开库再读，仍完整（不是只在内存里）
    db2 = chat_store.ChatStore(tmp_path / "chat.db")
    again = db2.page(10)["rows"]
    one = next(r for r in again if r["id"] == "m1")
    assert one["sticker"]["thumb"] == thumb
    two = next(r for r in again if r["id"] == "m2")
    assert json.loads(json.dumps(two["image"]))["caption"] == "测试图"
    db2.close()


def test_old_db_without_new_columns_migrates(tmp_path):
    import sqlite3
    p = tmp_path / "old.db"
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE msgs (id TEXT PRIMARY KEY, seq INTEGER NOT NULL, "
                "role TEXT NOT NULL, text TEXT NOT NULL, at TEXT, "
                "at_ms INTEGER NOT NULL DEFAULT 0, think TEXT, secs INTEGER, "
                "hidden INTEGER NOT NULL DEFAULT 0)")
    con.execute("INSERT INTO msgs(id,seq,role,text,at,at_ms,hidden) "
                "VALUES('old1',1,'pet','[表情包：老猫]','2026-12-20T20:00:00',1,0)")
    con.commit()
    con.close()
    db = chat_store.ChatStore(p)
    rows = db.page(10)["rows"]
    assert rows and rows[0]["text"] == "[表情包：老猫]"
    # 新字段可写可读
    res = db.append([{"id": "new1", "role": "pet", "text": "[表情包：新猫]",
                      "at": "2026-12-20T20:01:00",
                      "sticker": {"id": "x", "name": "新猫", "thumb": "data:image/png;base64,AA"}}])
    assert res["ok"]
    row = next(r for r in db.page(10)["rows"] if r["id"] == "new1")
    assert row["sticker"]["name"] == "新猫"
    db.close()
