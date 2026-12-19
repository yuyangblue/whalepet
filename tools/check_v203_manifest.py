# -*- coding: utf-8 -*-
"""v203 F6-5：插件 manifest 清单化校验。

隔离临时目录，造一个合法插件 + 两个坏 manifest（未知权限 / 入口缺失），
断言：坏插件只标自己、不拖累宿主，status 暴露 permissions/error/valid。
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import plugins  # noqa: E402

fail = []


def check(name, cond, detail=""):
    print(("PASS" if cond else "FAIL"), name, detail)
    if not cond:
        fail.append(name)


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
    root = Path(td) / "plugins"
    ok_dir = root / "ok"
    bad_perm_dir = root / "badperm"
    bad_entry_dir = root / "badentry"
    for d in (ok_dir, bad_perm_dir, bad_entry_dir):
        d.mkdir(parents=True)

    (ok_dir / "plugin.py").write_text(
        "def setup(ctx):\n    ctx.ok = True\n", encoding="utf-8")
    (ok_dir / "plugin.json").write_text(json.dumps({
        "id": "ok", "name": "合法插件", "version": "1.0",
        "permissions": ["tool"], "entry": "plugin.py"}, ensure_ascii=False),
        encoding="utf-8")

    (bad_perm_dir / "plugin.py").write_text("def setup(ctx):\n    pass\n", encoding="utf-8")
    (bad_perm_dir / "plugin.json").write_text(json.dumps({
        "id": "badperm", "permissions": ["hack"]}, ensure_ascii=False),
        encoding="utf-8")

    (bad_entry_dir / "plugin.json").write_text(json.dumps({
        "id": "badentry", "permissions": ["tool"], "entry": "nope.py"},
        ensure_ascii=False), encoding="utf-8")

    host = plugins.PluginHost([root], Path(td) / "settings.json")
    host.discover()

    check("合法插件 manifest 通过", host.meta["ok"]["_valid"] is True)
    check("合法插件权限保留", host.meta["ok"]["permissions"] == ["tool"])

    bp = host.meta["badperm"]
    check("未知权限标无效", bp["_valid"] is False and "未知权限" in "；".join(bp["_errors"]))

    be = host.meta["badentry"]
    check("入口缺失标无效", be["_valid"] is False and "入口文件不存在" in "；".join(be["_errors"]))

    ctx = host.load("ok")
    check("合法插件加载成功", ctx is not None)
    check("坏权限插件不加载", host.load("badperm") is None)
    check("坏入口插件不加载", host.load("badentry") is None)

    rows = {r["id"]: r for r in host.status()["items"]}
    check("状态行带 permissions", set(rows["ok"]["permissions"]) == {"tool"})
    check("状态行带 error 提示", "未知权限" in rows["badperm"]["error"])
    check("状态行 valid 标志", rows["badentry"]["valid"] is False and rows["ok"]["valid"])

print("\n%s" % ("全部通过" if not fail else "失败：%s" % fail))
sys.exit(1 if fail else 0)
