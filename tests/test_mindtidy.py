# -*- coding: utf-8 -*-
"""记忆整理核心 apply_patch 单测（纯函数，确定性）。"""
from chat import mindtidy as mt


def test_apply_patch_full():
    data = {
        "mem": {"core": {"summary": "老画像", "name": "小明"},
                "items": [{"text": "旧爱好是跑步", "kind": "preference"}]},
        "persona": {"tone": "warm", "cling": 1},
    }
    patch = {
        "add": [{"text": "在准备考研", "kind": "goal", "tags": ["考研"], "importance": 4}],
        "update": [{"from": "跑步", "to": "旧爱好是游泳"}],
        "delete": [],
        "core": {"summary": "很努力的学生", "traits": ["认真"]},
        "persona": {"tone": "calm"},
    }
    new, ch, md = mt.apply_patch(data, patch, "2026-12-29T03:30:00")
    texts = [x["text"] for x in new["mem"]["items"]]
    assert "在准备考研" in texts, texts
    assert "旧爱好是游泳" in texts and "旧爱好是跑步" not in texts, texts
    assert new["mem"]["core"]["summary"] == "很努力的学生"
    assert new["mem"]["core"]["name"] == "小明", "内核字段不应被改"
    assert "认真" in new["mem"]["core"]["traits"]
    assert new["persona"]["tone"] == "calm"
    # 入参未被就地修改
    assert data["mem"]["core"]["summary"] == "老画像"
    assert "# 长期记忆" in md


def test_add_dedupe_idempotent():
    data = {"mem": {"core": {}, "items": [{"text": "在准备考研", "kind": "fact"}]}}
    new, ch, _md = mt.apply_patch(data, {"add": [{"text": "在准备考研"}]}, "")
    assert len(new["mem"]["items"]) == 1 and ch["add"] == 0 and ch["skipped"] == 1, ch


def test_protect_identity_fields():
    data = {"mem": {"core": {"name": "小明", "city": "武汉", "school": "武大", "major": "计科"},
                    "items": []}}
    new, ch, _md = mt.apply_patch(data, {"core": {"name": "黑客", "city": "北京"}}, "")
    assert new["mem"]["core"]["name"] == "小明" and new["mem"]["core"]["city"] == "武汉", new["mem"]["core"]


def test_delete_unique_hit():
    data = {"mem": {"core": {}, "items": [{"text": "临时事项A"}, {"text": "另一件事"}]}}
    new, ch, _md = mt.apply_patch(data, {"delete": [{"text": "临时事项A"}]}, "")
    texts = [x["text"] for x in new["mem"]["items"]]
    assert "临时事项A" not in texts and "另一件事" in texts and ch["delete"] == 1, texts
