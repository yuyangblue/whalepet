# -*- coding: utf-8 -*-
"""v200 F3 全量导出离线冒烟检查。

用法：python tools/check_v200_export.py

隔离临时 APPDATA：
- 种一条聊天、一条待办、一条错题；
- 打包成 zip，校验 manifest 条目数与实际一致、消息按时间升序、
  包内无密钥值 / 本机绝对路径 / token，错题表格式正确；
- 同日重复导出不覆盖（-2 命名）；脱敏纯函数单测。
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import chat_store  # noqa: E402
import domain_store  # noqa: E402
import export_all  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="whale_export_check_", ignore_cleanup_errors=True) as tmp:
        os.environ["APPDATA"] = tmp
        app_dir = Path(tmp) / "app"
        app_dir.mkdir(parents=True, exist_ok=True)
        out_dir = Path(tmp) / "exports"

        # 种聊天原文（时间乱序插入，验导出升序）
        cs = chat_store.ChatStore(app_dir / "chat.db")
        cs.append([
            {"role": "assistant", "text": "晚上好呀", "at": "2026-12-10T21:00:00"},
            {"role": "user", "text": "帮我记一下明天交报告", "at": "2026-12-10T20:59:00"},
            {"role": "assistant", "text": "记好了", "at": "2026-12-10T21:01:00"},
        ])

        # 种学习域
        ds = domain_store.DomainStore(app_dir / "domain.db")
        ds.replace_domain("todos", [
            {"id": "t1", "text": "写实验报告", "date": "2026-12-11", "done": False},
        ], source="probe")
        ds.replace_domain("mistakes", [
            {"id": "m1", "subject": "线代", "text": "矩阵范数放缩", "next_due": "2026-12-18",
             "level": 2, "archived": False},
        ], source="probe")

        # 记忆文件 + 含密钥/绝对路径的 data.json
        (app_dir / "memory.md").write_text("- 周三下午有组会\n", encoding="utf-8")
        (app_dir / "data.json").write_text(json.dumps({
            "api_key": "sk-SECRET123456",
            "openai_token": "tok-abcd-xyz",
            "note": "存到 C:\\Users\\29469\\notes 目录",
            "pref": {"password": "hunter2", "name": "余炀"},
        }, ensure_ascii=False), encoding="utf-8")

        collected = export_all.collect(app_dir, domain_store=ds, chat_store=cs)
        assert len(collected["messages"]) == 3, collected["messages"]
        assert len(collected["learn"]["todos"]) == 1
        assert len(collected["learn"]["mistakes"]) == 1

        res = export_all.build_export(
            app_dir, out_dir, "v199", collected=collected,
            now=datetime(2026, 12, 15, 20, 0, 0))
        assert res["ok"] is True, res
        zpath = Path(res["path"])
        assert zpath.exists() and zpath.stat().st_size > 0

        # 第二次导出：同日不覆盖
        res2 = export_all.build_export(
            app_dir, out_dir, "v199", collected=collected,
            now=datetime(2026, 12, 15, 20, 5, 0))
        assert Path(res2["path"]) != zpath, (res["path"], res2["path"])

        with zipfile.ZipFile(zpath) as zf:
            names = zf.namelist()
            manifest = json.loads(zf.read("meta/manifest.json").decode("utf-8"))
            assert manifest["entry_count"] == len(names) - 1, (manifest["entry_count"], len(names))
            assert "meta/manifest.json" in names

            # manifest 里每个条目都真实存在
            for e in manifest["entries"]:
                assert e["name"] in names, e["name"]

            # 包内文本不得含密钥值 / 本机绝对路径 / token 明文
            blob_all = ""
            for n in names:
                blob_all += zf.read(n).decode("utf-8", errors="replace")
            assert "sk-SECRET123456" not in blob_all, "API Key 泄漏"
            assert "tok-abcd-xyz" not in blob_all, "token 泄漏"
            assert "hunter2" not in blob_all, "密码泄漏"
            assert re.search(r"[A-Za-z]:\\", blob_all) is None, "Windows 绝对路径泄漏"
            assert "/home/" not in blob_all and "/Users/" not in blob_all, "POSIX 路径泄漏"

            # 聊天升序
            msgs = [m["at"] for m in collected["messages"]]
            assert msgs == sorted(msgs), msgs

            # 错题表格式
            mistakes_md = zf.read("learn/mistakes.md").decode("utf-8")
            assert "| 题目 | 科目 | 下次复习 | 阶段 | 状态 |" in mistakes_md
            assert "| --- | --- | --- | --- | --- |" in mistakes_md
            assert "矩阵范数放缩" in mistakes_md

            # 计数对账
            assert manifest["counts"]["messages"] == 3
            assert manifest["counts"]["todos"] == 1
            assert manifest["counts"]["mistakes"] == 1

        cs.close()
        ds.close()

    # 纯函数单测
    assert export_all.scrub_text("见 C:\\Users\\x\\a.txt") == "见 <本地路径>"
    scrubbed = export_all.scrub_obj({"api_key": "x", "nested": {"token": "y"}, "ok": 1})
    assert scrubbed["api_key"] == "[已脱敏]"
    assert scrubbed["nested"]["token"] == "[已脱敏]"
    assert scrubbed["ok"] == 1
    assert export_all.messages_markdown([]).strip() == "# 聊天记录"

    print("PASS: v200 全量导出打包/脱敏/对账/去重通过")

    # Api 装配冒烟：隔离 APPDATA 起 Api，调 export_all_data 真实走一遍主程序通道
    with tempfile.TemporaryDirectory(prefix="whale_export_api_", ignore_cleanup_errors=True) as tmp2:
        os.environ["APPDATA"] = tmp2
        import main as app_main
        api = app_main.Api()
        res = api.export_all_data(False)
        assert res.get("ok") is True, res
        assert Path(res["path"]).exists(), res["path"]
        manifest = res["manifest"]
        assert manifest["entry_count"] >= 1, manifest
        print("PASS: Api export_all_data 主程序通道通过（%d 个文件）" % manifest["entry_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
