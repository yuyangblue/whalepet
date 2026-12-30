# -*- coding: utf-8 -*-
"""无界面测试隔离：必须在 import 业务模块前把 APPDATA 指到临时目录。"""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_TMP_APPDATA = Path(__file__).resolve().parent / "_tmp_appdata"
_TMP_APPDATA.mkdir(exist_ok=True)
os.environ["APPDATA"] = str(_TMP_APPDATA)
os.environ["WHALEPET_NO_WINOP"] = "1"
os.environ["WHALEPET_NO_TRAY"] = "1"
os.environ["WHALEPET_OFFSCREEN"] = "1"


def make_op(kind: str, **payload):
    payload["kind"] = kind
    payload["op_id"] = payload.get("op_id") or ("test-" + uuid.uuid4().hex)
    return payload


@pytest.fixture()
def domain_store(tmp_path):
    from domain.domain_store import DomainStore
    db = tmp_path / "domain.db"
    data = tmp_path / "data.json"
    store = DomainStore(db, data_path=data)
    yield store


@pytest.fixture()
def memory_files():
    return []


@pytest.fixture()
def domain_service(domain_store, memory_files):
    from domain.domain_service import DomainService
    def write_memory(text):
        memory_files.append(text)

    return DomainService(domain_store, mem_writer=write_memory)
