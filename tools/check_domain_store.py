# -*- coding: utf-8 -*-
"""v174 分域库自检：首次迁移、重复启动、前端同步、备份恢复、动作回执。"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from domain_store import DomainStore
from action_center import ActionCenter


def fixture():
    return {
        "todos": [
            {"id": "t1", "text": "写实验", "date": "2026-12-14", "done": False},
            {"id": "t2", "text": "背单词", "at": "2026-12-13T21:00", "done": True},
        ],
        "dues": [{"id": "d1", "name": "六级", "date": "2026-12-19"}],
        "focus": [{"d": "2026-12-13", "min": 25, "at": 1}],
        "sched": [{"id": "s1", "title": "夜间复盘", "kind": "daily", "time": "22:30"}],
        "courses": [{"id": "c1", "name": "离散数学", "day": 1, "start": "09:50", "end": "11:25"}],
        "checkins": {"2026-12-13": True},
        "ckTasks": [{"id": "k1", "name": "每天一道编程题", "days": {"2026-12-13": True}}],
        "mistakes": [{"id": "m1", "text": "哈希冲突", "subject": "数据结构"}],
        "inbox": [{"id": "i1", "text": "记得交表", "at": "2026-12-13T10:00"}],
        "doneDays": {"2026-12-13": 2},
        "mem": {
            "core": {"name": "鱼汤", "preferences": ["简洁"]},
            "items": [
                {"id": "mem1", "text": "用户希望被叫作鱼汤", "source": "chat",
                 "weight": 4, "createdAt": "2026-12-13T00:00:00Z", "expiresAt": None},
                {"id": "mem2", "text": "每天做一道编程题", "source": "chat",
                 "weight": 3, "createdAt": "2026-12-13T00:00:00Z", "expiresAt": None},
            ],
        },
        "memFile": "# 记事本\n- 鱼汤\n",
        "goals": [{"id": "g1", "title": "刷完六级真题", "steps": [{"text": "听力", "done": False}]}],
    }


def assert_eq(a, b, label):
    if a != b:
        raise AssertionError("%s 不一致\n got=%r\nwant=%r" % (label, a, b))


def main():
    root = Path(tempfile.mkdtemp(prefix="whale_domain_"))
    try:
        data_path = root / "data.json"
        data_path.write_text(json.dumps(fixture(), ensure_ascii=False), encoding="utf-8")
        store = DomainStore(root / "domain.db", data_path=data_path)
        first = store.migrate(fixture(), backup_dir=root / "backups", source="test")
        assert first["ok"], first
        assert first["backup"].get("data"), first
        status = store.status()
        assert status["ok"], status
        counts = {d["domain"]: d["actual_count"] for d in status["domains"]}
        assert counts["todos"] == 2 and counts["memory"] == 2 and counts["checkins"] == 1, counts
        assert all(d["ok"] for d in status["domains"]), status
        assert all(d.get("typed_count") == d.get("record_count") for d in status["domains"]
                   if d.get("typed_count") is not None), status

        q_todo = store.query("todos", {"done": 0})
        assert q_todo["ok"] and [r["text"] for r in q_todo["rows"]] == ["写实验"], q_todo
        q_course = store.query("courses", {"day": 1})
        assert q_course["ok"] and q_course["rows"][0]["name"] == "离散数学", q_course
        q_mem = store.query("memory", {"source": "chat"})
        assert q_mem["ok"] and q_mem["n"] == 2, q_mem
        assert not store.query("todos", {"unknown": 1})["ok"]

        loaded = {}
        store.load_into(loaded)
        for key in ("todos", "dues", "focus", "sched", "courses", "ckTasks",
                    "mistakes", "inbox", "goals"):
            assert_eq(loaded.get(key), fixture().get(key), key)
        assert_eq(loaded.get("checkins"), fixture()["checkins"], "checkins")
        assert_eq(loaded.get("doneDays"), fixture()["doneDays"], "doneDays")
        assert_eq(loaded.get("memFile"), fixture()["memFile"], "memFile")
        assert_eq(loaded["mem"]["items"], fixture()["mem"]["items"], "memory items")
        assert_eq(loaded["mem"]["core"], fixture()["mem"]["core"], "memory core")

        again = store.migrate(fixture(), backup_dir=root / "backups", source="test")
        assert again["ok"], again
        assert all(d.get("skipped") for d in again["domains"]), again

        # 迁移完成后再留一份，用来验证恢复确实能回到有数据的版本。
        post = store.backup(root / "backups", "post-migrate")
        assert post.get("db"), post

        changed = fixture()
        changed["todos"] = []
        changed["mem"]["items"][0]["text"] = "用户希望被叫作鱼汤（已改）"
        changed["checkins"]["2026-12-14"] = True
        sync = store.sync_from_data(changed, source="test-save")
        assert sync["ok"], sync
        out = {}
        store.load_into(out)
        assert_eq(out["todos"], [], "清空 todos")
        assert_eq(out["mem"]["items"][0]["text"], "用户希望被叫作鱼汤（已改）", "更新 memory")
        assert_eq(out["checkins"]["2026-12-14"], True, "新增 checkin")

        # 动作回执：完成、重启、重复确认；以及执行中被中断的恢复。
        center = ActionCenter(ttl=900, store=store)
        prop = center.propose("ui_tool", {"name": "todo_add", "args": {"text": "x"}},
                              desc="测试动作")
        assert prop["ok"] and prop["status"] == "pending", prop
        done = center.apply(prop["action_id"], lambda kind, args, op: {"ok": True, "summary": "done"})
        assert done["ok"] and done["status"] == "done", done
        center2 = ActionCenter(ttl=900, store=store)
        restored = center2.status(prop["action_id"])
        assert restored["ok"] and restored["status"] == "done", restored
        dedup = center2.apply(prop["action_id"], lambda *a: {"ok": True, "summary": "again"})
        assert dedup.get("dedup") and dedup["status"] == "done", dedup

        interrupted = dict(store.load_actions()[0])
        interrupted["action_id"] = "a-interrupted"
        interrupted["status"] = "executing"
        interrupted["at"] = 1
        store.save_action(interrupted)
        center3 = ActionCenter(ttl=900, store=store)
        got = center3.status("a-interrupted")
        assert got["status"] == "failed" and "执行到一半" in got.get("err", ""), got

        # 备份恢复：把迁移后的库换回来，域回到备份时的状态。
        rest = store.restore(post["db"])
        assert rest["ok"], rest
        restored_data = {}
        store.load_into(restored_data)
        assert_eq(restored_data["todos"], fixture()["todos"], "恢复 todos")
        print("PASS: 分域迁移 / 重复启动 / 同步 / 动作回执 / 中断恢复 / 备份恢复")
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
