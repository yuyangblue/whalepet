# -*- coding: utf-8 -*-
import importlib.util
import json
from pathlib import Path

PLUGINS = Path(__file__).resolve().parents[1] / "integrations" / "plugins.py"
spec = importlib.util.spec_from_file_location("plugin_host_under_test", PLUGINS)
plugins_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugins_mod)


def write_plugin(root, pid, version, marker):
    d = root / pid
    d.mkdir(parents=True, exist_ok=True)
    (d / "plugin.json").write_text(json.dumps({
        "id": pid, "name": pid, "version": version, "entry": "plugin.py",
    }), encoding="utf-8")
    (d / "plugin.py").write_text('MARKER = "%s"\n' % marker, encoding="utf-8")
    return d


def test_seed_installs_new_plugin(tmp_path):
    src = tmp_path / "src"
    dst = tmp_path / "user-plugins"
    write_plugin(src, "qq", "1.9", "new")
    host = plugins_mod.PluginHost([dst], tmp_path / "plugins.json")

    host.seed(src)

    assert (dst / "qq" / "plugin.py").read_text("utf-8").endswith('"new"\n')


def test_seed_upgrades_older_builtin_and_backs_up(tmp_path):
    src = tmp_path / "src"
    dst = tmp_path / "user-plugins"
    write_plugin(src, "qq", "1.9", "new-code")
    old = write_plugin(dst, "qq", "1.2", "old-code")
    extra = old / "local-extra.txt"
    extra.write_text("keep", encoding="utf-8")

    host = plugins_mod.PluginHost([dst], tmp_path / "plugins.json")
    host.seed(src)

    assert json.loads((dst / "qq" / "plugin.json").read_text("utf-8"))["version"] == "1.9"
    assert "new-code" in (dst / "qq" / "plugin.py").read_text("utf-8")
    # 合并升级不删除插件目录中的额外文件；配置本来就在上级 plugins.json。
    assert (dst / "qq" / "local-extra.txt").read_text("utf-8") == "keep"
    backups = list((tmp_path / "plugin_backups").glob("qq_1_2_*"))
    assert len(backups) == 1
    assert "old-code" in (backups[0] / "plugin.py").read_text("utf-8")


def test_seed_does_not_downgrade_same_or_newer(tmp_path):
    src = tmp_path / "src"
    dst = tmp_path / "user-plugins"
    write_plugin(src, "qq", "1.9", "bundled")
    write_plugin(dst, "qq", "1.10", "user-newer")

    host = plugins_mod.PluginHost([dst], tmp_path / "plugins.json")
    host.seed(src)

    assert "user-newer" in (dst / "qq" / "plugin.py").read_text("utf-8")
    assert not (tmp_path / "plugin_backups").exists()
