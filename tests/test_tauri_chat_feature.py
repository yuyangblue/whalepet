# -*- coding: utf-8 -*-
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FEATURE = ROOT / "tauri" / "src" / "features" / "chat"


def test_chat_feature_is_layered_with_send():
    api = (FEATURE / "api.ts").read_text(encoding="utf-8")
    types = (FEATURE / "types.ts").read_text(encoding="utf-8")
    view = (FEATURE / "ChatView.vue").read_text(encoding="utf-8")

    assert "getJson" in api and "/api/chat/messages" in api
    assert "/api/chat/search" in api and "fetchChatPage" in api
    assert "postJson" in api and "/api/chat/send" in api and "sendChatMessage" in api
    assert "streamRequest" in api and "/api/agent/chat/stream" in api and "streamChatMessage" in api
    assert "fetchChatPage" in view and "from './api'" in view
    assert "fetch(" not in view
    assert "ChatMessage" in types and "ChatPage" in types and "ChatSendResult" in types
    assert "hasImage" in types and "files" in types
    assert "streamChatMessage" in view and "streamingText" in view and "chat-composer" in view
    assert "pendingImages" in view and "onPickImages" in view
    assert "runSearch" in view and "clearSearch" in view and "loadEarlier" in view


def test_sidecar_bundles_chat_reader():
    sidecar = (ROOT / "study_sidecar.py").read_text(encoding="utf-8")
    spec = (ROOT / "study_sidecar.spec").read_text(encoding="utf-8")
    server = (ROOT / "core" / "static_server.py").read_text(encoding="utf-8")

    assert "ChatHub" in sidecar and "/api/chat/" in sidecar
    assert "api_prefixes=(\"/api/study/\", \"/api/chat/\", \"/api/plugins/\", \"/api/pet/\", \"/api/agent/\", \"/api/settings/\", \"/api/qq/\")" in sidecar
    assert '"chat.chat_hub"' in spec and '"chat.chat_store"' in spec
    assert '"chat.chat_send_hub"' in spec and '"core.dpapi"' in spec and '"core.file_lock"' in spec
    assert "api_prefixes" in server
