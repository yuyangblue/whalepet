# -*- coding: utf-8 -*-
from conftest import make_op
from domain.domain_service import DomainService, mem_add_item

def test_memory_defaults_and_merge_max_strength():
    items = []
    first = mem_add_item(items, "喜欢手账风界面", "chat")
    assert first["weight"] == 3
    assert first["confidence"] == 0.6
    assert first["lastUsedAt"] is None
    assert first["uses"] == 0

    second = mem_add_item(
        items,
        "喜欢手账风界面",
        "import",
        {"weight": 5, "confidence": 0.9, "tags": ["ui", "偏好"]},
    )
    assert second["id"] == first["id"]
    assert len(items) == 1
    assert items[0]["weight"] == 5
    assert items[0]["confidence"] == 0.9
    assert "ui" in items[0]["tags"]


def test_memory_delete_removes_markdown_and_does_not_return(domain_service, memory_files):
    added = domain_service.apply(make_op("memory_add", text="测试记忆-删除我"))
    assert added["ok"] is True, added
    assert any("测试记忆-删除我" in text for text in memory_files)

    deleted = domain_service.apply(make_op("memory_delete", id=added["id"]))
    assert deleted["ok"] is True, deleted

    items = domain_service._list("memory")
    assert all(t.get("deleted") for t in items if t["id"] == added["id"])
    assert "测试记忆-删除我" not in memory_files[-1]

    reopened = DomainService(domain_service.store)
    active = [x for x in reopened._list("memory") if not x.get("deleted")]
    assert not any(x["id"] == added["id"] for x in active)
    assert "测试记忆-删除我" not in reopened._mem_file()


def test_memory_update_writes_both_domains(domain_service):
    added = domain_service.apply(make_op("memory_add", text="旧的记忆内容"))
    assert added["ok"]
    upd = domain_service.apply(make_op(
        "memory_update", **{"from": "旧的记忆内容", "to": "新的记忆内容"}
    ))
    assert upd["ok"] is True, upd
    text = domain_service._mem_file()
    assert "新的记忆内容" in text
    assert "旧的记忆内容" not in text
