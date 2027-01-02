# -*- coding: utf-8 -*-
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FEATURE = ROOT / "tauri" / "src" / "features" / "chat"


def test_chat_feature_is_layered_with_send():
    api = (FEATURE / "api.ts").read_text(encoding="utf-8")
    types = (FEATURE / "types.ts").read_text(encoding="utf-8")
    view = (FEATURE / "ChatView.vue").read_text(encoding="utf-8")
    session = (FEATURE / "useChatSession.ts").read_text(encoding="utf-8")

    assert "getJson" in api and "/api/chat/messages" in api
    assert "/api/chat/search" in api and "fetchChatPage" in api
    assert "postJson" in api and "/api/chat/send" in api and "sendChatMessage" in api
    assert "streamRequest" in api and "/api/agent/chat/stream" in api and "streamChatMessage" in api
    assert "fetchChatPage" in session and "from './api'" in session
    assert "fetch(" not in view and "fetch(" not in session
    assert "ChatMessage" in types and "ChatPage" in types and "ChatSendResult" in types
    assert "hasImage" in types and "files" in types
    assert "streamChatMessage" in session and "streamingText" in view and "chat-composer" in view
    assert "pendingImages" in view and "onPickImages" in view
    assert "runSearch" in view and "clearSearch" in view and "loadEarlier" in view
    assert "<textarea" in view and "autoGrow" in view and "onDraftKeydown" in view
    assert "shiftKey" in session and "isComposing" in session
    assert "chat-bubble" in view and "chat-avatar" in view
    assert "chat-edit-box" in view


def test_chat_skin_is_dual_theme_and_single_bubble():
    tokens = (ROOT / "tauri" / "src" / "shared" / "star-tokens.css").read_text(encoding="utf-8")
    skin = (ROOT / "tauri" / "src" / "shared" / "star-chat.css").read_text(encoding="utf-8")
    view = (FEATURE / "ChatView.vue").read_text(encoding="utf-8")

    assert "--chat-pet-bg" in tokens and "--chat-user-bg" in tokens
    assert '[data-theme="dark"]' in tokens
    assert "--chat-pet-bg" in skin and "--chat-user-bg" in skin
    assert ".chat-bubble" in skin and ".chat-avatar" in skin and ".chat-thinking" in skin
    assert "gradient(135deg, var(--coral-soft), #fff)" not in skin
    assert "prefers-reduced-motion" in skin
    assert "gradient(135deg, var(--coral-soft), #fff)" not in view


def test_sidecar_bundles_chat_reader():
    sidecar = (ROOT / "study_sidecar.py").read_text(encoding="utf-8")
    spec = (ROOT / "study_sidecar.spec").read_text(encoding="utf-8")
    server = (ROOT / "core" / "static_server.py").read_text(encoding="utf-8")

    assert "ChatHub" in sidecar and "/api/chat/" in sidecar
    assert "api_prefixes=(\"/api/study/\", \"/api/chat/\", \"/api/plugins/\", \"/api/pet/\", \"/api/agent/\", \"/api/settings/\", \"/api/qq/\")" in sidecar
    assert '"chat.chat_hub"' in spec and '"chat.chat_store"' in spec
    assert '"chat.chat_send_hub"' in spec and '"core.dpapi"' in spec and '"core.file_lock"' in spec
    assert "api_prefixes" in server


def test_chat_page_is_notebook_skin_with_model_in_composer():
    """聊天页手账本皮肤：横线纸页+装订环+胶带+便签+鲸鱼贴纸；顶部无标题，模型切换在输入框旁。"""
    view = (ROOT / "tauri" / "src" / "features" / "chat" / "ChatView.vue").read_text(encoding="utf-8")
    css = (ROOT / "tauri" / "src" / "shared" / "star-chat.css").read_text(encoding="utf-8")

    # 顶部不再有对话记录标题头，也不照搬学习平台头部/统计卡
    assert 'class="chat-head"' not in view and "chat-head-ico" not in view
    assert "study-head" not in view and "study-summary" not in view and "study-stat" not in view
    # 手账本装饰节点
    assert "nb-rings" in view and "nb-tabs" in view and "nb-whale" in view and "nb-star" in view
    # 模型切换移进输入条
    composer_part = view.split('class="chat-composer"', 1)[1]
    assert 'class="chat-model"' in composer_part
    assert "chat-model" not in view.split('class="chat-composer"', 1)[0]
    # 侧栏文案去掉装饰尾巴符号
    assert "打开学习平台" in view and "查看完整学习平台 ›" not in view and "完整课表 ›" not in view

    # 手账本样式：横线纸、装订环、页签、贴纸、便签、胶带、缎带标题、印章按钮
    assert ".shell.star .chat-page .chat-panel" in css
    assert "repeating-linear-gradient(180deg, transparent 0 29px" in css
    assert ".shell.star .chat-page .nb-rings" in css and ".shell.star .chat-page .nb-tabs" in css
    assert ".shell.star .chat-page .nb-whale" in css and ".shell.star .chat-page .nb-star" in css
    assert "font-family: var(--font-display)" in css
    assert ".shell.star .chat-page .chat-msg.pet .chat-text" in css
    assert ".shell.star .chat-page .chat-msg.mine .chat-bubble" in css
    assert ".shell.star .chat-page .chat-composer form::before" in css
    assert ".shell.star .chat-page .chat-aside::before" in css and ".shell.star .chat-page .chat-aside::after" in css
    assert ".shell.star .chat-page .aside-head" in css and "clip-path" in css
    assert '.shell.star .chat-page .chat-composer form > button[type="submit"]' in css
    # 深浅双主题覆盖
    assert '[data-theme="dark"] .shell.star .chat-page .chat-panel' in css
    assert '[data-theme="dark"] .shell.star .chat-page .nb-rings' in css
    assert "prefers-reduced-motion" in css


def test_standalone_study_checkin_uses_plan_timeline_page():
    """独立学习平台的打卡页也要有新的按计划时间线详情页。"""
    js = (ROOT / "tauri" / "public" / "study" / "views" / "checkin.js").read_text(encoding="utf-8")
    css = (ROOT / "tauri" / "public" / "study.css").read_text(encoding="utf-8")
    main = (ROOT / "tauri" / "public" / "study" / "main.js").read_text(encoding="utf-8")

    assert "openPlanPage" in js and "renderCheckinPage" in js and "editingPlan" in js
    assert "ck2-timeline" in js and "ck2-line" in js and "ck2-flow" in js and "ck2-node" in js
    assert "checkin_plan" in js and "checkin_step" in js
    assert "保存今日记录" in js and "撤销今日打卡" in js and "订计划" in js and "顺着计划" in js
    # 保存记录用 checkin_update，不动步骤/打卡状态
    assert "checkin_update" in js
    assert ".ck2-line" in css and "@keyframes ck2-drop" in css and ".ck2-scroll" in css
    assert "prefers-reduced-motion" in css
    assert "checkin.js?v=22" in main


def test_study_platform_add_forms_collapsed_by_default():
    """独立学习平台：新增打卡习惯 / 记一条错题或疑惑 / 加课程三张表单卡默认折叠，点标题展开。"""
    css = (ROOT / "tauri" / "public" / "study.css").read_text(encoding="utf-8")
    assert ".card.fold-card:not(.open) > .fold-body{display:none}" in css
    assert "fold-mark" in css and "fold-in" in css and "prefers-reduced-motion" in css
    for rel, flag in (("views/checkin.js", "addOpen"), ("views/mistake.js", "MK_ADD_OPEN"), ("views/course.js", "ADD_OPEN")):
        src = (ROOT / "tauri" / "public" / "study" / rel).read_text(encoding="utf-8")
        assert f"let {flag} = false" in src, rel
        assert "fold-card" in src and "fold-head" in src and "fold-mark" in src and "fold-body" in src, rel
        assert "Enter" in src and "toggleFold" in src, rel
    assert "新增打卡习惯" in (ROOT / "tauri" / "public" / "study" / "views" / "checkin.js").read_text(encoding="utf-8")


def test_proactive_assistant_messages_render_as_pet():
    """后台主动消息历史角色是 assistant，要按糯米正常消息渲染（大头像/正常字号），不是小字铅笔提示。"""
    view = (ROOT / "tauri" / "src" / "features" / "chat" / "ChatView.vue").read_text(encoding="utf-8")
    session = (ROOT / "tauri" / "src" / "features" / "chat" / "useChatSession.ts").read_text(encoding="utf-8")
    assert "role === 'pet' || role === 'assistant'" in session
    # 前端消息分类函数里 assistant 归到 pet 分支
    body = session.split("function messageClass", 1)[1].split("}", 1)[0]
    assert "isPetRole(role)" in body and "'pet'" in body
    # 头像也要按 isPetRole 渲染（历史 assistant 角色同样有糯米头像）
    assert 'v-if="isPetRole(row.role)"' in view


def test_other_main_pages_use_star_journal_chapter_skin():
    """主窗其余页面统一「星海手账·四册手帖」皮肤：各自主题色 + 纸卡叠层/胶带/缎带标题/贴纸装饰。"""
    root = ROOT / "tauri" / "src"
    pages = (root / "shared" / "star-pages.css").read_text(encoding="utf-8")
    main = (root / "main.ts").read_text(encoding="utf-8")
    memory = (root / "features" / "memory" / "MemoryView.vue").read_text(encoding="utf-8")

    assert "./shared/star-pages.css" in main
    assert 'class="feature-page memory-page"' in memory
    # 四册各自主题色令牌
    for cls in ("memory-page", "plugins-page", "qq-page", "pet-page"):
        assert f".feature-page.{cls}" in pages, cls
    assert "--pg-ribbon" in pages and "--pg-soft" in pages
    # 统一纸卡：叠纸底 + 顶部胶带 + 缎带标题
    assert ".panel::before" in pages and ".panel::after" in pages
    assert "background: var(--pg-ribbon)" in pages and "clip-path" in pages
    # 各册标志性装饰
    assert ".memory-list li::before" in pages                       # 记忆：左侧竖胶带便签
    assert ".plugin-card::before" in pages and ".plugin-stat::before" in pages  # 插件：胶带卡
    assert 'content: "✉"' in pages and ".qq-group h2" in pages     # QQ：邮票角标 + 缎带分组
    assert "border: 6px solid #fffdf8" in pages and ".pet-panel::before" in pages  # 桌宠：拍立得 + 胶带
    assert "prefers-reduced-motion" in pages


def test_study_settings_only_has_study_preferences_and_journal_skin():
    """独立学习平台设置页：只留手账外观与数据备份，删掉模型/陪伴/权限/定时任务/文件搜索/更新/自启，手账风美化。"""
    src = (ROOT / "tauri" / "public" / "study-settings.js").read_text(encoding="utf-8")
    css = (ROOT / "tauri" / "public" / "study-settings.css").read_text(encoding="utf-8")
    html = (ROOT / "tauri" / "public" / "legacy-study.html").read_text(encoding="utf-8")
    main = (ROOT / "tauri" / "public" / "study" / "main.js").read_text(encoding="utf-8")

    # 只保留学习平台自己的两块设置：手账外观（主题）与数据备份
    assert "手账外观" in src and "数据备份" in src
    assert "ss-theme-opt" in src and "study-theme" in src and "__setStudyTheme" in src
    assert "备份手账数据" in src and "/api/settings/export" in src
    # 主程序设置全部移出学习平台设置页
    for junk in ("陪伴节奏", "对话设置", "休息提醒", "权限设置", "定时任务", "文件与搜索",
                 "应用更新", "开机自启", "模型与连接", "生成诊断包", "ss-model", "ssCompMode"):
        assert junk not in src, junk
    for path in ("/api/settings/model", "/api/settings/approval", "/api/settings/companion",
                 "/api/settings/chatopts", "/api/settings/rest", "/api/settings/schedules",
                 "/api/settings/files", "/api/settings/update", "/api/settings/diagnostics"):
        assert path not in src, path
    # 手账本皮肤：叠纸纸面 / 胶带 / 鲸鱼徽章 / 手账印章 / 缎带标题（复用学习平台 .card .btn .tag）
    assert "ss-book" in src and 'class="tape ss-tape"' in src and "ss-seal" in src
    assert 'class="card ss-card"' in src and 'class="btn pri"' in src
    # 设置页样式已外提到 study-settings.css，不再内联在 JS 里
    assert "createElement('style')" not in src
    assert "study-settings.css" in html and 'href="study-settings.css?v=1"' in html
    assert "--paper-noise" in css and "--wave-svg" in css and 'data-theme="dark"' in css
    assert "@keyframes ss-pop" in css and "prefers-reduced-motion" in css
    assert ".ss-book" in css and ".ss-theme-opt" in css
    # 主题开关与左下角按钮统一走 __setStudyTheme，缓存版本号同步
    assert "window.__setStudyTheme" in main
    assert "study-settings.js?v=5" in html and "study/main.js?v=29" in html
    assert "study.css?v=24" in html
