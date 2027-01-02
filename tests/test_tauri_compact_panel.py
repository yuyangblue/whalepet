# -*- coding: utf-8 -*-
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAURI = ROOT / "tauri"


def _rust() -> str:
    return (TAURI / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")


def test_compact_panel_window_and_frontend_entry():
    config = json.loads(
        (TAURI / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))
    windows = {window["label"]: window for window in config["app"]["windows"]}
    assert list(windows) == ["pet"], "隐藏窗口应按需创建，避免开机常驻多个 WebView2 渲染进程"
    lazy = json.loads(
        (TAURI / "src-tauri" / "lazy-windows.json").read_text(encoding="utf-8"))
    panel = lazy["panel"]

    assert panel["url"] == "panel.html"
    assert set(lazy) == {"main", "panel", "study"}
    assert "fn ensure_window" in _rust()
    assert "include_str!(\"../lazy-windows.json\")" in _rust()
    assert panel["transparent"] is True
    assert panel["decorations"] is False
    assert panel["alwaysOnTop"] is True
    assert panel["skipTaskbar"] is True
    assert panel["resizable"] is False
    assert panel["visible"] is False

    vite = (TAURI / "vite.config.ts").read_text(encoding="utf-8")
    assert "panel: 'panel.html'" in vite
    assert (TAURI / "panel.html").is_file()
    assert (TAURI / "src" / "panel.ts").is_file()
    assert (TAURI / "src" / "CompactPanel.vue").is_file()


def test_compact_panel_rust_commands_and_capability():
    rust = _rust()
    capabilities = json.loads(
        (TAURI / "src-tauri" / "capabilities" / "default.json").read_text(encoding="utf-8"))

    for cmd in ("hide_compact_panel", "open_main_feature", "play_pet_motion", "toggle_compact_panel"):
        assert f"fn {cmd}" in rust, cmd
        assert f"{cmd}," in rust, f"{cmd} 未注册到 invoke_handler"

    assert "panel" in capabilities["windows"]
    assert "打开小蓝单" in rust
    assert "toggle_compact_panel_impl(" in rust


def test_compact_panel_uses_pet_usage_and_navigation_events():
    panel = (TAURI / "src" / "CompactPanel.vue").read_text(encoding="utf-8")
    app = (TAURI / "src" / "App.vue").read_text(encoding="utf-8")
    pet = (TAURI / "src" / "PetWindow.vue").read_text(encoding="utf-8")

    assert "fetchPetUsage" in panel and "fetchPetStatus" in panel
    assert "open_study" in panel and "hide_compact_panel" in panel
    assert "play_pet_motion" in panel

    assert "navigate-feature" in app and "listen" in app
    assert "navigate-feature" in _rust()

    assert "play-motion" in pet and "toggle_compact_panel" in pet


def test_compact_chat_can_expand_to_main_chat():
    chat = (TAURI / "src" / "features" / "compact" / "CompactChat.vue").read_text(encoding="utf-8")
    assert "openFullChat" in chat
    assert "open_main_feature" in chat and "feature: 'chat'" in chat
    assert "hide_compact_panel" in chat
    assert "放大聊天平台" in chat


def test_next_class_card_opens_full_timetable():
    rust = _rust()
    more = (TAURI / "src" / "features" / "compact" / "MorePanel.vue").read_text(encoding="utf-8")
    course = (TAURI / "src" / "features" / "compact" / "CourseMini.vue").read_text(encoding="utf-8")
    chat = (TAURI / "src" / "features" / "chat" / "ChatView.vue").read_text(encoding="utf-8")
    aside = (TAURI / "src" / "features" / "chat" / "useStudyAside.ts").read_text(encoding="utf-8")
    main_js = (TAURI / "public" / "study" / "main.js").read_text(encoding="utf-8")
    capabilities = json.loads(
        (TAURI / "src-tauri" / "capabilities" / "default.json").read_text(encoding="utf-8"))

    assert "study" in capabilities["windows"]
    assert "fn open_study_view" in rust
    assert "open_study_view," in rust
    assert "open-study-view" in rust
    assert "open_study_view" in more and "view: 'plan'" in more and "openTimetable" in more
    assert 'class="next-class"' in more and '@click="openTimetable"' in more
    assert "open_study_view" in course and "view: 'plan'" in course
    assert "openTimetable" in chat and "open_study_view" in aside
    assert "open-study-view" in main_js and "switchView" in main_js


def test_pet_auto_dress_daily_outfit():
    wardrobe = (TAURI / "src" / "features" / "pet" / "wardrobe.ts").read_text(encoding="utf-8")
    pet = (TAURI / "src" / "PetWindow.vue").read_text(encoding="utf-8")
    panel = (TAURI / "src" / "CompactPanel.vue").read_text(encoding="utf-8")
    api = (TAURI / "src" / "features" / "pet" / "api.ts").read_text(encoding="utf-8")
    hub = (ROOT / "integrations" / "pet_hub.py").read_text(encoding="utf-8")

    assert "randomOutfit" in wardrobe and "THEME_DOTS" in wardrobe
    assert "maybeAutoDress" in pet and "autoDressDate" in pet and "wardrobe-updated" in pet
    assert "toggleAutoDress" in panel and "每天早上自己挑一套搭配" in panel
    assert "autoDress" in api and "autoDressDate" in api
    assert "autoDress" in hub and "autoDressDate" in hub


def test_compact_panel_wardrobe_ui_and_events():
    panel = (TAURI / "src" / "CompactPanel.vue").read_text(encoding="utf-8")
    pet = (TAURI / "src" / "PetWindow.vue").read_text(encoding="utf-8")
    api = (TAURI / "src" / "features" / "pet" / "api.ts").read_text(encoding="utf-8")
    wardrobe = (TAURI / "src" / "features" / "pet" / "wardrobe.ts").read_text(encoding="utf-8")
    page = (TAURI / "pet.html").read_text(encoding="utf-8")

    assert "fetchWardrobe" in api and "saveWardrobe" in api
    assert "/api/pet/wardrobe" in api
    assert "WEAR_PARTS" in wardrobe and "THEME_DOTS" in wardrobe and "THEMES" in wardrobe
    assert "toggleWardrobe" in panel and "pickWear" in panel and "pickTheme" in panel
    assert "toggleWearOption" in panel and "toggleWearOption" in wardrobe
    assert "toggleWearOption" in wardrobe.split("export function randomOutfit", 1)[1]
    assert "wardrobe-updated" in panel
    assert "applyWardrobeFrame" in pet and "applyThemeFilter" in pet
    assert "wardrobe-updated" in pet
    assert "/live2d/vendor/expressions.js" in page
    assert (TAURI / "public" / "live2d" / "vendor" / "expressions.js").is_file()
    assert (TAURI / "public" / "theme_0.png").is_file()


def test_wardrobe_slots_cover_all_native_expressions():
    """移植 A8Chann 的槽位配置后：所有槽位选项必须对应模型自带 exp3 表情，且 44 个表情全部可用。"""
    import json
    import re

    wardrobe = (TAURI / "src" / "features" / "pet" / "wardrobe.ts").read_text(encoding="utf-8")
    hub = (ROOT / "integrations" / "pet_hub.py").read_text(encoding="utf-8")
    exp_js = (TAURI / "public" / "live2d" / "vendor" / "expressions.js").read_text(encoding="utf-8")
    native = json.loads(exp_js.split("window.EXPRESSIONS=", 1)[1].strip().rstrip(";"))
    assert len(native) == 44

    part_ids = re.findall(r"\{\s*id: '([a-z]+)',\s*name:", wardrobe)
    assert len(part_ids) == 18
    assert set(part_ids) == set(re.findall(r'"([a-z]+)"', hub.split("WEAR_SLOTS = (", 1)[1].split(")", 1)[0]))
    assert "hand" not in part_ids and "scene" not in part_ids

    # opt('表情名', ...) 收集 + 自定义组合（白魔爪 = 魔爪 + 魔爪换色）
    used = set(re.findall(r"opt\('([^']+)'", wardrobe))
    for arr in re.findall(r"exprs:\s*\[([^\]]+)\]", wardrobe):
        used.update(re.findall(r"'([^']+)'", arr))
    assert used == set(native), "衣柜选项没有覆盖全部 44 个自带表情：" + str(sorted(set(native) - used))

    # 旧槽位迁移仍在
    assert '"撤回", "画笔", "橡皮", "蛋包饭"' in hub
    assert '"鲸鱼放桌上": "whale"' in hub


def test_checkin_plan_timeline_detail_page():
    root = ROOT / "tauri" / "src"
    detail = (root / "features" / "checkin" / "CheckinDetail.vue").read_text(encoding="utf-8")
    compact = (root / "features" / "compact" / "CheckinPanel.vue").read_text(encoding="utf-8")
    study = (root / "features" / "study" / "StudyCheckinBlock.vue").read_text(encoding="utf-8")
    api = (root / "features" / "study" / "api.ts").read_text(encoding="utf-8")

    # 详情页：左侧时间线 + 向下流动的光点 + 步骤节点卡片
    assert "cd-line" in detail and "cd-flow" in detail and "cd-node" in detail and "cd-card" in detail
    assert "@keyframes cd-drop" in detail and "prefers-reduced-motion" in detail
    assert "checkinPlan" in detail and "checkinStep" in detail and "checkinMark" in detail
    assert "订计划" in detail and "保存计划" in detail and "顺着计划" in detail
    assert "scrollIntoView" in detail and "overflow-y: auto" in detail
    # 接口封装
    assert "checkinPlan" in api and "checkinStep" in api and "/api/study/apply" in api
    assert "checkin_plan" in api and "checkin_step" in api
    # 小蓝单：点某个打卡进入独立详情页，返回回到列表
    assert "CheckinDetail" in compact and "selectedTask" in compact and "openDetail" in compact
    assert "cd-host" in compact and "onDetailChanged" in compact
    # 学习平台打卡块也能进入同一详情页
    assert "CheckinDetail" in study and "detailTask" in study and "openDetail" in study
