# -*- coding: utf-8 -*-
"""v198 F4 托盘未读聚合与标签离线冒烟检查。

用法：python tools/check_v198_tray.py

在临时 APPDATA 里建 Api，不启动窗口，只验：
- tray_unread 只保留 >0 的来源计数；非法值被清洗；
- _tray_unread_label 无未读时为「消息」，有未读时按来源拼「未读：QQ n 条 / 微信 n 条」；
- 清空计数后标签回到「消息」。
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="whale_tray_check_") as tmp:
        os.environ["APPDATA"] = tmp
        import main as app_main

        api = app_main.Api()

        # 无未读：默认标签
        assert api._tray_unread_label() == "消息", api._tray_unread_label()

        # 聚合：0/负数/非法值被过滤，正数保留
        res = api.tray_unread({"qq": 2, "wx": 1, "web": 0, "bot": -3, "bad": "x"})
        assert res.get("ok") is True, res
        assert res["unread"] == {"qq": 2, "wx": 1}, res["unread"]
        assert api._tray_unread_label() == "未读：QQ 2 条 / 微信 1 条", api._tray_unread_label()

        # 再上报单一来源，覆盖而非累加
        res2 = api.tray_unread({"qq": 5})
        assert res2["unread"] == {"qq": 5}, res2["unread"]
        assert "QQ 5 条" in api._tray_unread_label(), api._tray_unread_label()

        # 清空：回到默认标签
        api.tray_unread({})
        assert api._tray_unread_label() == "消息", api._tray_unread_label()

        print("PASS: v198 托盘未读聚合/标签冒烟通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
