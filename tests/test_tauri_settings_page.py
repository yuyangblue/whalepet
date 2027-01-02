# -*- coding: utf-8 -*-
"""主窗「设置」页 + 聊天页无 Key 引导 / 模型配置小窗 + 更新入口回归。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "tauri" / "src"


def test_main_window_has_settings_page_with_all_app_settings():
    registry = (SRC / "features" / "registry.ts").read_text(encoding="utf-8")
    app = (SRC / "App.vue").read_text(encoding="utf-8")
    view = (SRC / "features" / "settings" / "SettingsView.vue").read_text(encoding="utf-8")
    logic = "\n".join(
        p.read_text(encoding="utf-8")
        for p in sorted((SRC / "features" / "settings").glob("use*.ts"))
    )
    css = (SRC / "shared" / "star-settings.css").read_text(encoding="utf-8")
    pages = (SRC / "shared" / "star-pages.css").read_text(encoding="utf-8")
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    nav = (SRC / "shared" / "nav.ts").read_text(encoding="utf-8")

    assert "SettingsView" in registry and "id: 'settings'" in registry
    assert "settings: '#B9C8F2'" in app and "whalepet:open-feature" in app
    assert "navigate-anchor" in app and "openFeature(active.value, anchor)" in app
    assert "./shared/star-settings.css" in main
    assert "export function openFeature" in nav

    # 主程序设置全部回到主窗「设置」页
    assert 'class="feature-page settings-page"' in view
    for title in ("模型与连接", "陪伴节奏", "对话设置", "休息提醒", "权限设置",
                  "定时任务", "文件与搜索", "备份与诊断", "应用更新", "其他"):
        assert title in view, title
    for api_path in ("/api/settings/model", "/api/settings/model/test", "/api/settings/model/clear",
                     "/api/settings/companion", "/api/settings/chatopts", "/api/settings/rest",
                     "/api/settings/approval", "/api/settings/schedules", "/api/settings/files",
                     "/api/settings/export/reveal", "/api/settings/update/check"):
        assert api_path in logic, api_path
    assert "'/api/settings/' + kind" in logic
    assert "runExport('export')" in view and "runExport('diagnostics')" in view
    assert "update_app" in logic and "get_autostart" in logic and "set_autostart" in logic
    # 更新卡：版本 + changelog + 签名提示 + 一键更新
    assert "当前版本" in view and "changelog" in view and "清单签名有效" in view
    assert "一键更新" in view and "检查更新" in view
    # 没配 Key 时高亮 + 锚点定位
    assert "st-need-key" in view and "panel-model" in view and "focusAnchor" in view

    # 手账皮肤：加入星海手账公共选择器 + 设置册自己的表单样式
    assert ".feature-page.settings-page" in pages
    assert ".feature-page.settings-page" in css
    assert ".settings-grid" in css and ".st-btn" in css and ".st-check" in css
    assert ".st-notes" in css and "prefers-reduced-motion" in css
    assert '[data-theme="dark"] .shell.star .feature-page.settings-page' in css


def test_chat_page_onboards_missing_api_key_and_has_inline_model_config():
    view = (SRC / "features" / "chat" / "ChatView.vue").read_text(encoding="utf-8")
    model = (SRC / "features" / "chat" / "useModelConfig.ts").read_text(encoding="utf-8")
    css = (SRC / "shared" / "star-chat.css").read_text(encoding="utf-8")

    # 没配 Key：糯米发带链接的引导气泡，点链接切到主窗设置并定位到模型卡
    assert "chat-setup-tip" in view and "chat-setup-link" in view
    assert "needSetup && !searchingNow" in view
    assert "modelLoaded.value && !modelKeySet.value" in model
    assert "去设置里填 API Key" in view and "openSettings" in view
    assert "openFeature('settings', 'model')" in model
    # 输入条旁边内置模型配置小框
    assert "chat-model-cfg" in view and "chat-model-pop" in view
    composer = view.split('class="chat-composer"', 1)[1]
    assert "chat-model-cfg" in composer and "chat-model-pop" in composer
    assert "cfgBase" in view and "cfgKey" in view and "cfgModel" in view
    assert "saveModelConfig" in view and "testModelConfig" in view and "clearModelKey" in view
    assert "onDocMouseDown" in model and "'Escape'" in model
    assert "whalepet:model-changed" in model
    # 样式：引导链接高亮 + 小框便签皮肤（深浅色走令牌）
    assert ".shell.star .chat-page .chat-setup-link" in css
    assert ".shell.star .chat-page .chat-model-cfg" in css
    assert ".shell.star .chat-page .chat-model-pop" in css
    assert ".shell.star .chat-page .chat-model-field input" in css
    assert "@keyframes chat-pop-in" in css and "prefers-reduced-motion" in css


def test_compact_panel_update_entry_opens_main_settings_and_shows_version():
    more = (SRC / "features" / "compact" / "MorePanel.vue").read_text(encoding="utf-8")
    rust = (ROOT / "tauri" / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    app = (SRC / "App.vue").read_text(encoding="utf-8")

    assert "open_main_feature" in more and "feature: 'settings', anchor: 'update'" in more
    assert "appVersion()" in more and "0.1.0" not in more
    assert "appVer" in more
    # Rust 命令支持可选 anchor 并单独发 navigate-anchor 事件；主窗新建时用 MainPending + main_ready 兜底
    assert "anchor: Option<String>" in rust
    assert '"navigate-anchor"' in rust
    assert "struct MainPending" in rust and "async fn main_ready" in rust
    assert "main_ready" in rust.split("invoke_handler", 1)[1]
    assert "invoke<{ feature?: string; anchor?: string }>('main_ready')" in app
