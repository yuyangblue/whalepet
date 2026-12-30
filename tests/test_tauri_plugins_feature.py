# -*- coding: utf-8 -*-
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FEATURE = ROOT / "tauri" / "src" / "features" / "plugins"


def test_plugins_feature_is_layered_with_safe_write():
    api = (FEATURE / "api.ts").read_text(encoding="utf-8")
    types = (FEATURE / "types.ts").read_text(encoding="utf-8")
    view = (FEATURE / "PluginsView.vue").read_text(encoding="utf-8")

    assert "getJson" in api and "postJson" in api and "/api/plugins/list" in api
    assert "togglePlugin" in api and "setPluginConfig" in api
    assert "/api/plugins/toggle" in api and "/api/plugins/config" in api
    assert "fetchPluginList" in view and "from './api'" in view
    assert "fetch(" not in view
    assert "PluginItem" in types and "PluginConfigItem" in types
    assert "secretSetCount" in types and "hasValue" in types
    assert "toggle" in view and "saveConfig" in view and "saveSecret" in view
    assert "保存密钥" in view and "setPluginSecret" in view and "details" in view
    assert "执行插件代码" in view


def test_plugins_sidecar_bundles_manifests_without_plugin_code():
    sidecar = (ROOT / "study_sidecar.py").read_text(encoding="utf-8")
    spec = (ROOT / "study_sidecar.spec").read_text(encoding="utf-8")
    hub = (ROOT / "integrations" / "plugins_hub.py").read_text(encoding="utf-8")

    assert "PluginsHub" in sidecar and "/api/plugins/" in sidecar
    assert 'api_prefixes=("/api/study/", "/api/chat/", "/api/plugins/", "/api/pet/", "/api/agent/", "/api/settings/", "/api/qq/")' in sidecar
    assert "_plugin_manifest_datas" in spec and '"plugins/../../' not in spec
    assert '"integrations.plugins_hub"' in spec and '"core.local_api"' in spec
    assert "from plugins import" not in hub
    assert "exec" not in hub and "importlib" not in hub
