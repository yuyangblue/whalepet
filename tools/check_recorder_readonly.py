# -*- coding: utf-8 -*-
"""LLBot chat-recorder 只读诊断脚本（总表 §18 第 1 步）。

只通过 SQLite ``mode=ro`` 打开 recorder 数据库，不写库、不写 WAL、不请求 LLBot。
默认只输出 schema、行数、时间范围和媒体字段结构，不打印聊天正文；需要抽样时
显式加 ``--sample N``，正文仍会截断，加 ``--show-text`` 才显示文本片段。

用法：
    python tools/check_recorder_readonly.py
    python tools/check_recorder_readonly.py --db "X:\\path\\database.db" --json
    python tools/check_recorder_readonly.py --sample 5
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DB = (
    Path(__file__).resolve().parents[2]
    / "qq-agent" / "LuckyLillia-Desktop" / "bin" / "llbot"
    / "data" / "instances" / "default" / "database.db"
)
RECORDER_TABLE = "chat_recorder_messages"
TIME_HINTS = ("timestamp", "msg_time", "msgtime", "sent_at", "created_at", "time")
GROUP_HINTS = ("group_id", "group_uin", "peer_id", "chat_id", "target_id", "conversation_id")
SENDER_HINTS = ("user_id", "sender_id", "sender_uin", "from_id", "author_id")
MEDIA_HINTS = ("media", "image", "file", "attach", "extra", "raw")
TEXT_HINTS = ("text", "content", "message", "raw", "summary")


def _quote(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


def _connect_readonly(db_path: Path) -> sqlite3.Connection:
    uri = db_path.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=3)
    conn.row_factory = sqlite3.Row
    # 双保险：即使 URI 参数被旧驱动忽略，也禁止本连接执行写操作。
    conn.execute("PRAGMA query_only=ON")
    return conn


def _infer_time_unit(max_value) -> str:
    try:
        v = float(max_value)
    except (TypeError, ValueError):
        return "text_or_unknown"
    if v > 1e17:
        return "nanoseconds_or_unknown"
    if v > 1e14:
        return "microseconds"
    if v > 1e11:
        return "milliseconds"
    if v > 1e8:
        return "seconds"
    return "unknown_numeric"


def _to_iso(value, unit: str):
    try:
        v = float(value)
        if unit == "milliseconds":
            v /= 1000.0
        elif unit == "microseconds":
            v /= 1_000_000.0
        elif unit == "nanoseconds_or_unknown":
            v /= 1_000_000_000.0
        if v <= 0:
            return None
        return datetime.fromtimestamp(v, tz=timezone.utc).astimezone().isoformat(timespec="seconds")
    except Exception:
        return None


def _column_names(conn: sqlite3.Connection, table: str):
    rows = conn.execute(f"PRAGMA table_info({_quote(table)})").fetchall()
    return [dict(r) for r in rows]


def _safe_json_shape(value):
    if value is None or value == "":
        return {"empty": True}
    if not isinstance(value, str):
        return {"type": type(value).__name__}
    try:
        parsed = json.loads(value)
    except Exception:
        return {"type": "text", "json": False, "length": len(value)}
    if isinstance(parsed, dict):
        return {"type": "object", "keys": [str(k) for k in parsed.keys()][:20]}
    if isinstance(parsed, list):
        first_keys = []
        if parsed and isinstance(parsed[0], dict):
            first_keys = [str(k) for k in parsed[0].keys()][:20]
        return {"type": "array", "length": len(parsed), "firstItemKeys": first_keys}
    return {"type": type(parsed).__name__, "json": True}


def _sample_rows(conn, table: str, columns, limit: int, show_text: bool):
    if limit <= 0:
        return []
    col_names = [c["name"] for c in columns]
    order_col = next((h for h in TIME_HINTS if h in col_names), None)
    sql = f"SELECT * FROM {_quote(table)}"
    if order_col:
        sql += f" ORDER BY {_quote(order_col)} DESC"
    sql += f" LIMIT {int(max(1, min(limit, 20)))}"
    out = []
    for row in conn.execute(sql).fetchall():
        item = {}
        for name in col_names:
            value = row[name]
            lname = name.lower()
            is_text = any(h in lname for h in TEXT_HINTS)
            is_media = any(h in lname for h in MEDIA_HINTS)
            if is_media and isinstance(value, str):
                item[name] = _safe_json_shape(value)
            elif is_text and not show_text:
                item[name] = {
                    "redacted": True,
                    "length": len(value) if isinstance(value, str) else None,
                    "type": type(value).__name__,
                }
            elif isinstance(value, str):
                item[name] = value[:120]
            else:
                item[name] = value
        out.append(item)
    return out


def diagnose(db_path: str | Path, sample: int = 0, show_text: bool = False) -> dict:
    path = Path(db_path)
    result = {
        "ok": False,
        "db": str(path),
        "exists": path.is_file(),
        "access": "sqlite_mode_ro",
        "table": RECORDER_TABLE,
    }
    if not path.is_file():
        result["error"] = "database_not_found"
        return result

    # 只报告文件位，不修改权限/文件。
    try:
        result["bytes"] = path.stat().st_size
    except OSError:
        pass

    conn = None
    try:
        conn = _connect_readonly(path)
        tables = [
            r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        result["tables"] = tables
        if RECORDER_TABLE not in tables:
            result["error"] = "recorder_table_not_found"
            result["ok"] = True  # 库可读，只是 recorder 尚未建表；退出码由 main 区分。
            return result

        columns = _column_names(conn, RECORDER_TABLE)
        col_names = [c["name"] for c in columns]
        result["schema"] = {
            "sql": conn.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
                (RECORDER_TABLE,),
            ).fetchone()[0],
            "columns": columns,
        }
        count = conn.execute(
            f"SELECT COUNT(*) FROM {_quote(RECORDER_TABLE)}"
        ).fetchone()[0]
        result["count"] = int(count)

        time_col = next((h for h in TIME_HINTS if h in col_names), None)
        if time_col:
            mn, mx = conn.execute(
                f"SELECT MIN({_quote(time_col)}), MAX({_quote(time_col)}) "
                f"FROM {_quote(RECORDER_TABLE)}"
            ).fetchone()
            unit = _infer_time_unit(mx)
            result["timeRange"] = {
                "column": time_col,
                "min": mn,
                "max": mx,
                "unitGuess": unit,
                "minIso": _to_iso(mn, unit),
                "maxIso": _to_iso(mx, unit),
            }

        for label, hints in (("groups", GROUP_HINTS), ("senders", SENDER_HINTS)):
            col = next((h for h in hints if h in col_names), None)
            if col:
                distinct = conn.execute(
                    f"SELECT COUNT(DISTINCT {_quote(col)}) "
                    f"FROM {_quote(RECORDER_TABLE)}"
                ).fetchone()[0]
                result[label] = {"column": col, "distinct": int(distinct)}

        media_cols = [
            n for n in col_names
            if any(h in n.lower() for h in MEDIA_HINTS)
        ]
        media = {}
        for col in media_cols[:8]:
            nonempty = conn.execute(
                f"SELECT COUNT(*) FROM {_quote(RECORDER_TABLE)} "
                f"WHERE {_quote(col)} IS NOT NULL AND {_quote(col)} != ''"
            ).fetchone()[0]
            shape = None
            sample_value = conn.execute(
                f"SELECT {_quote(col)} FROM {_quote(RECORDER_TABLE)} "
                f"WHERE {_quote(col)} IS NOT NULL AND {_quote(col)} != '' LIMIT 1"
            ).fetchone()
            if sample_value is not None:
                shape = _safe_json_shape(sample_value[0])
            media[col] = {"nonEmpty": int(nonempty), "sampleShape": shape}
        if media:
            result["mediaColumns"] = media

        if sample:
            result["samples"] = _sample_rows(
                conn, RECORDER_TABLE, columns, sample, show_text)

        result["ok"] = True
        return result
    except sqlite3.Error as e:
        result["error"] = "sqlite_error"
        result["detail"] = str(e)
        return result
    finally:
        if conn is not None:
            conn.close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="LLBot chat-recorder 只读诊断")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="database.db 路径")
    parser.add_argument("--sample", type=int, default=0, help="抽样最新 N 条（最多 20）")
    parser.add_argument("--show-text", action="store_true", help="显示截断后的文本字段")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    report = diagnose(args.db, sample=args.sample, show_text=args.show_text)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    else:
        print("recorder 数据库：", report["db"])
        if not report["exists"]:
            print("结果：数据库不存在（LLBot/recorder 可能还没启动过）")
            return 2
        print("表：", ", ".join(report.get("tables") or []) or "(无)")
        if report.get("error") == "recorder_table_not_found":
            print("结果：库可读，但还没有 chat_recorder_messages 表")
            return 3
        if not report["ok"]:
            print("读取失败：", report.get("detail") or report.get("error"))
            return 4
        print("消息数：", report.get("count", 0))
        tr = report.get("timeRange")
        if tr:
            print("时间列 %s：%s ~ %s（推测 %s）" % (
                tr["column"], tr.get("minIso") or tr["min"],
                tr.get("maxIso") or tr["max"], tr["unitGuess"]))
        for key in ("groups", "senders"):
            item = report.get(key)
            if item:
                print("%s：%s 列，%d 个不同值" % (key, item["column"], item["distinct"]))
        if report.get("mediaColumns"):
            print("媒体/扩展字段：")
            for col, info in report["mediaColumns"].items():
                print("  - %s: %d 条非空，%s" % (
                    col, info["nonEmpty"],
                    json.dumps(info.get("sampleShape"), ensure_ascii=False)))
        if args.sample:
            print("抽样：", json.dumps(report.get("samples") or [], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
