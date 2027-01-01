# -*- coding: utf-8 -*-
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAURI = ROOT / "tauri"


def test_pet_window_uses_existing_live2d_runtime_and_model():
    page = (TAURI / "pet.html").read_text(encoding="utf-8")
    view = (TAURI / "src" / "PetWindow.vue").read_text(encoding="utf-8")

    assert "/live2d/vendor/pixi.min.js" in page
    assert "/live2d/vendor/live2dcubismcore.min.js" in page
    assert "/live2d/vendor/cubism4.min.js" in page
    assert page.index("pixi.min.js") < page.index("cubism4.min.js")
    assert (TAURI / "public" / "live2d" / "model" / "c_0120.model3.json").is_file()
    assert (TAURI / "public" / "live2d" / "model" / "c_0120.moc3").is_file()
    assert "new PIXI.Application" in view
    assert "Live2DModel.from(" in view
    assert "'/live2d/model/c_0120.model3.json'" in view
    assert "liveReady" in view and "pet-live2d" in view


def test_tauri_tray_and_pet_toggle_contract():
    rust = (TAURI / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    cargo = (TAURI / "src-tauri" / "Cargo.toml").read_text(encoding="utf-8")

    assert "tray-icon" in cargo
    assert "TrayIconBuilder" in rust and "setup_tray" in rust
    assert "打开主面板" in rust and "显示/隐藏桌宠" in rust and "退出糯米" in rust
    assert "toggle_pet_window" in rust and "quit_app" in rust


def test_tauri_pet_window_config_and_frontend_entry():
    config = json.loads(
        (TAURI / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))
    windows = {window["label"]: window for window in config["app"]["windows"]}
    pet = windows["pet"]

    assert pet["url"] == "pet.html"
    assert pet["transparent"] is True
    assert pet["decorations"] is False
    assert pet["alwaysOnTop"] is True
    assert pet["skipTaskbar"] is True
    assert pet["resizable"] is False
    assert pet["focus"] is False

    vite = (TAURI / "vite.config.ts").read_text(encoding="utf-8")
    assert "pet: 'pet.html'" in vite
    assert (TAURI / "pet.html").is_file()
    assert (TAURI / "src" / "PetWindow.vue").is_file()


def test_tauri_pet_window_drag_and_commands():
    view = (TAURI / "src" / "PetWindow.vue").read_text(encoding="utf-8")
    rust = (TAURI / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")

    assert "@pointerdown" in view and "startDragging" in view
    assert "toggle_compact_panel" in view and "set_pet_hit_rects" in view
    assert "fetchPetStatus" in view and "quit_app" in view
    assert "fn show_main_window" in rust
    assert "fn set_pet_click_through" in rust
    assert "fn set_pet_hit_rects" in rust
    assert "fn quit_app" in rust
    assert "show_main_window," in rust
    assert "set_pet_click_through," in rust
    assert "set_pet_hit_rects," in rust


def test_tauri_pet_window_parity_interactions():
    view = (TAURI / "src" / "PetWindow.vue").read_text(encoding="utf-8")

    assert "idleAction" in view and "idleShows" in view
    assert "petHold" in view and "holdTimer" in view
    assert "liveModel.focus" in view and "onStagePointerLeave" in view
    assert "startFpsGovernor" in view and "maxFPS" in view
    assert "onStagePointerMove" in view and "startDragging" in view
    assert "onWheel" in view and "@wheel.prevent" in view


def test_tauri_pet_window_pixel_click_through_contract():
    view = (TAURI / "src" / "PetWindow.vue").read_text(encoding="utf-8")
    rust = (TAURI / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")

    assert "petPixelMask" in view and "whaleHitRects" in view
    assert "set_pet_hit_rects" in view and "startDragging" in view
    assert "start_pet_hit_test" in rust
    assert "set_ignore_cursor_events" in rust
    assert "cursor_position" in rust
    assert "read_pet_position" in rust and "write_pet_position" in rust
    assert "WindowEvent::Moved" in rust and "clamp_pet_position" in rust


def test_tauri_pet_global_shortcut_contract():
    rust = (TAURI / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    cargo = (TAURI / "src-tauri" / "Cargo.toml").read_text(encoding="utf-8")

    assert "tauri-plugin-global-shortcut" in cargo
    assert "with_shortcuts([\"ctrl+shift+n\"])" in rust
    assert "Code::KeyN" in rust and "Modifiers::SHIFT" in rust
    assert "toggle_pet_window_impl(app)" in rust


def test_tauri_default_opens_pet_and_feet_hug_model():
    config = json.loads(
        (TAURI / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))
    windows = {window["label"]: window for window in config["app"]["windows"]}
    lazy = json.loads(
        (TAURI / "src-tauri" / "lazy-windows.json").read_text(encoding="utf-8"))
    assert windows["pet"]["visible"] is True
    assert lazy["main"]["visible"] is False
    assert list(windows) == ["pet"]

    view = (TAURI / "src" / "PetWindow.vue").read_text(encoding="utf-8")
    css = (TAURI / "src" / "pet-window.css").read_text(encoding="utf-8")
    assert "height - baseModelHeight * scale" in view
    assert "(bbox.y + bbox.h) * unit" in view
    assert "margin-top: -4px" in css
    assert "pet-feet" in css
    rust = (TAURI / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    assert 'windows_subsystem = "windows"' in rust


def test_tauri_pet_window_scale_collapse_and_capability():
    view = (TAURI / "src" / "PetWindow.vue").read_text(encoding="utf-8")
    rust = (TAURI / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    capabilities = json.loads(
        (TAURI / "src-tauri" / "capabilities" / "default.json").read_text(encoding="utf-8"))

    assert "set_pet_layout" in view and "set_pet_layout" in rust
    assert "adjustScale" in view and "toggleCollapsed" in view
    assert "pet-collapsed-bar" in view
    assert "place_pet_bottom_right" in rust
    assert "pet" in capabilities["windows"]
    assert "core:window:allow-start-dragging" in capabilities["permissions"]
