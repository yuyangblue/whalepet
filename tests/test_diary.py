# -*- coding: utf-8 -*-
from conftest import make_op
from domain.domain_service import DomainService, today_key

def _active_memory(service):
    return [x for x in service._list("memory") if not x.get("deleted")]


def _chat():
    return [
        {"role": "user", "text": "今天图论作业写得有点累，不过最短路终于搞懂了", "at": today_key() + "T10:00:00"},
        {"role": "pet", "text": "嗯，搞懂的瞬间还是很值的，明天可以再找一题巩固。", "at": today_key() + "T10:01:00"},
        {"role": "user", "text": "发你好", "at": today_key() + "T10:02:00"},
    ]


def test_diary_chat_facts_extract_quotes_and_moods(domain_service):
    facts = domain_service.diary_facts(today_key(), messages=_chat())
    assert facts["has_chat"] is True
    assert facts["can_compose"] is True
    assert facts["user_count"] == 1  # 纯指令不计入可引用的实质用户发言
    assert facts["chat_count"] == 3
    assert facts["moods"]
    assert "图论" in facts["quotes"][0]


def test_diary_activity_without_chat_is_not_companion_diary(domain_service):
    day = today_key()
    todo = domain_service.apply(make_op("todo_add", text="写完实验报告", date=day))
    assert todo["ok"]
    assert domain_service.apply(make_op("todo_done", id=todo["id"]))["ok"]
    domain_service.apply(make_op("day_log", study_min=45, topics=["离散数学"], mode="add"))

    facts = domain_service.diary_facts(day)
    assert facts["has_activity"] is True
    assert facts["can_compose"] is False
    assert DomainService.diary_compose(facts) == ""


def test_diary_compose_uses_chat_not_task_report():
    facts = {
        "day": "2026-12-18", "chat_count": 8, "user_name": "鱼汤",
        "quotes": ["今天图论作业写得有点累，不过最短路终于搞懂了"],
        "moods": ["说过累或困"], "topics": ["图论"], "can_compose": True,
    }
    text = DomainService.diary_compose(facts)
    assert 40 <= len(text) <= 120
    assert "图论" in text
    assert "完成了" not in text and "打卡" not in text


def test_diary_save_idempotent_companion_episode(domain_service):
    day = today_key()
    first = domain_service.apply(make_op("diary_save", day=day, messages=_chat()))
    assert first["ok"] is True, first
    text = first["data"]["text"]
    assert 40 <= len(text) <= 120

    second = domain_service.apply(make_op("diary_save", day=day, messages=_chat()))
    assert second["ok"] is True
    assert second.get("already") is True
    # v242：人格日记独立存 diary 域，不再写进长期记忆/memory.md，避免被当普通 episode 召回
    assert _active_memory(domain_service) == []
    assert "图论" not in domain_service._mem_file()
    rec = domain_service._map("diary")[day]
    assert rec["kind"] == "companion"
    assert rec["diaryKey"] == "pet-diary:" + day
    assert rec["day"] == day
    assert "图论" in rec["text"]
    assert rec["facts"].get("can_compose") is True


def test_legacy_memory_diary_migrates_to_diary_domain(domain_store, memory_files):
    legacy = {
        "id": "m_old_diary", "text": "今天图论作业写得有点累，不过最短路终于搞懂了，晚上聊了很多。",
        "kind": "episode", "weight": 2, "confidence": 0.72,
        "category": "pet_diary", "tags": ["pet-diary", "companion", "2026-12-20"],
        "diaryKey": "pet-diary:2026-12-20", "diaryKind": "companion",
        "diaryDay": "2026-12-20", "facts": {"can_compose": True}, "createdAt": "2026-12-20T22:00:00",
    }
    domain_store.replace_domain("memory", [legacy], source="test", bump=True)
    domain_store.replace_domain("memory_file", "- " + legacy["text"], source="test", bump=True)
    svc = DomainService(domain_store, mem_writer=lambda t: memory_files.append(t))
    mem = svc._list("memory")
    assert len(mem) == 1 and mem[0].get("deleted") is True
    assert _active_memory(svc) == []
    rec = svc._map("diary")["2026-12-20"]
    assert rec["id"] == "m_old_diary" and rec["text"] == legacy["text"]
    assert "图论" not in svc._mem_file()
    assert all("图论" not in x for x in memory_files)


def test_empty_chat_day_does_not_generate(domain_service):
    r = domain_service.apply(make_op("diary_save", day=today_key()))
    assert r["ok"] is False
    assert r.get("code") == "E_EMPTY_CHAT_DAY"
    assert _active_memory(domain_service) == []


def test_too_short_model_text_falls_back_to_chat(domain_service):
    r = domain_service.apply(make_op(
        "diary_save", day=today_key(), messages=_chat(), text="太短了"
    ))
    assert r["ok"] is True, r
    assert 40 <= len(r["data"]["text"]) <= 120
    assert "图论" in r["data"]["text"]
