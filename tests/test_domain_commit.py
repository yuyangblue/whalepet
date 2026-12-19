# -*- coding: utf-8 -*-
from conftest import make_op


def test_unknown_write_kind_is_rejected(domain_service):
    r = domain_service.apply(make_op("not_a_real_kind", text="x"))
    assert r["ok"] is False
    assert r.get("code") == "E_NOT_MIGRATED"


def test_unchanged_domain_sync_does_not_add_revision(domain_service):
    added = domain_service.apply(make_op("todo_add", text="版本守卫"))
    assert added["ok"]
    rev = added["sync"]["rev"]

    db = domain_service.store._conn()
    try:
        before = db.execute("SELECT COUNT(*) FROM domain_revisions WHERE domain='todos'").fetchone()[0]
    finally:
        db.close()

    items = domain_service._list("todos")
    sync = domain_service.store.sync_from_data(
        {"todos": items, "domainRev": {"todos": rev}}, guard=True
    )
    assert sync["ok"] is True, sync
    assert sync["domains"][0].get("skipped") is True

    db = domain_service.store._conn()
    try:
        after = db.execute("SELECT COUNT(*) FROM domain_revisions WHERE domain='todos'").fetchone()[0]
        version = domain_service.store.domain_version("todos")
    finally:
        db.close()
    assert after == before
    assert version == rev


def test_same_op_id_is_idempotent(domain_service):
    op = make_op("todo_add", text="同一次重试")
    first = domain_service.apply(op)
    second = domain_service.apply(op)
    assert first["ok"] and second["ok"]
    assert second.get("dedup") is True
    assert len(domain_service._list("todos")) == 1
