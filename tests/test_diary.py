# -*- coding: utf-8 -*-
from conftest import make_op
from domain_service import DomainService, today_key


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
    assert len(_active_memory(domain_service)) == 1

    item = _active_memory(domain_service)[0]
    assert item["kind"] == "episode"
    assert item["diaryKind"] == "companion"
    assert item["weight"] == 2
    assert item["confidence"] == 0.72
    assert "pet-diary" in item["tags"] and "companion" in item["tags"] and day in item["tags"]
    assert item["diaryKey"] == "pet-diary:" + day
    assert "图论" in item["text"]
    assert "图论" in domain_service._mem_file()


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
