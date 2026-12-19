# -*- coding: utf-8 -*-
"""recorder 只读诊断脚本：临时库验证 schema/时间单位/媒体 JSON，不触碰真实 LLBot。"""
import importlib.util
import sqlite3
from pathlib import Path


def _load_script():
    path = Path(__file__).resolve().parents[1] / "tools" / "check_recorder_readonly.py"
    spec = importlib.util.spec_from_file_location("check_recorder_readonly", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_diagnose_missing_db(tmp_path):
    mod = _load_script()
    report = mod.diagnose(tmp_path / "missing.db")
    assert report["ok"] is False
    assert report["error"] == "database_not_found"
    assert mod.main(["--db", str(tmp_path / "missing.db")]) == 2


def test_diagnose_recorder_table_without_writing(tmp_path):
    mod = _load_script()
    db = tmp_path / "database.db"
    conn = sqlite3.connect(db)
    conn.execute("""
        CREATE TABLE chat_recorder_messages (
            id INTEGER PRIMARY KEY,
            group_id TEXT,
            sender_id TEXT,
            timestamp INTEGER,
            text TEXT,
            mediaJson TEXT
        )
    """)
    conn.executemany(
        "INSERT INTO chat_recorder_messages VALUES (?, ?, ?, ?, ?, ?)",
        [
            (1, "g1", "u1", 1766120000000, "第一条", '[{"type":"image","url":"x"}]'),
            (2, "g1", "u2", 1766120060000, "第二条", None),
        ],
    )
    conn.commit()
    conn.close()

    report = mod.diagnose(db, sample=1)
    assert report["ok"] is True
    assert report["count"] == 2
    assert report["timeRange"]["unitGuess"] == "milliseconds"
    assert report["timeRange"]["maxIso"] is not None
    assert report["groups"]["distinct"] == 1
    assert report["senders"]["distinct"] == 2
    media = report["mediaColumns"]["mediaJson"]
    assert media["nonEmpty"] == 1
    assert media["sampleShape"]["type"] == "array"
    assert media["sampleShape"]["firstItemKeys"] == ["type", "url"]
    # 默认不泄露正文，只报告长度和类型。
    assert report["samples"][0]["text"]["redacted"] is True

    shown = mod.diagnose(db, sample=1, show_text=True)
    assert shown["samples"][0]["text"] == "第二条"

    # 只读连接不应产生 WAL 文件，原库仍可正常打开且数据不变。
    assert not (tmp_path / "database.db-wal").exists()
    check = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    assert check.execute("SELECT COUNT(*) FROM chat_recorder_messages").fetchone()[0] == 2
    check.close()


def test_diagnose_existing_db_without_recorder_table(tmp_path):
    mod = _load_script()
    db = tmp_path / "other.db"
    sqlite3.connect(db).execute("CREATE TABLE one_plugin_state (k TEXT)").close()
    report = mod.diagnose(db)
    assert report["ok"] is True
    assert report["error"] == "recorder_table_not_found"
    assert mod.main(["--db", str(db)]) == 3
