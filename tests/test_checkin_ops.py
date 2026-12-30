# -*- coding: utf-8 -*-
from conftest import make_op
from domain.domain_service import today_key

def test_checkin_mark_same_day_idempotent(domain_service):
    added = domain_service.apply(make_op("checkin_add", name="背单词"))
    assert added["ok"] is True, added
    cid = added["data"]["id"]

    first = domain_service.apply(make_op("checkin_mark", id=cid))
    assert first["ok"] is True, first
    assert first.get("already") is not True

    second = domain_service.apply(make_op("checkin_mark", keyword="背单词"))
    assert second["ok"] is True
    assert second.get("already") is True

    tasks = domain_service._list("checkin_tasks")
    assert len(tasks) == 1
    assert tasks[0]["days"].get(today_key()) is True

    merged = domain_service.store.read_domain("checkins", {})
    assert merged.get(today_key()) is True
