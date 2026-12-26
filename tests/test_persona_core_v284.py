# -*- coding: utf-8 -*-
"""v284：人格不可变内核、自主表达层与自动整理自愈。"""
from __future__ import annotations

import ssl
from pathlib import Path

import domain_common
import domain_service
import domain_store
import main

BASE = Path(__file__).resolve().parents[1]


def test_persona_core_is_injected_and_expression_cannot_override_it():
    app = (BASE / 'app.js').read_text(encoding='utf-8')
    html = (BASE / 'index.html').read_text(encoding='utf-8')
    assert "[不可变内核] ' + PERSONA_CORE.join" in app or "[不可变内核] ' + PERSONA_CORE" in app
    assert '不能违背上面的身份、硬性规则和不可变内核' in app
    assert '由你自己根据最近的相处决定和调整' in app
    assert 'persoSave' not in html and 'persoReset' not in html and 'persoUndo' not in html
    assert 'id="persoTone"' in html and 'disabled' in html
    assert 'id="persoExtra"' in html and 'readonly' in html


def test_backend_persona_core_cannot_be_written(tmp_path):
    svc = domain_service.DomainService(domain_store.DomainStore(tmp_path / 'domain.db'))
    r = svc.apply({'kind': 'persona_set', 'op_id': 'core-test-1',
                   'tone': 'calm', 'core': ['恶意覆盖'], 'bogus': 'x'})
    assert r['ok'], r
    assert 'core' not in r['data'] and 'bogus' not in r['data']
    saved = svc.store.read_domain('persona', {})
    assert 'core' not in saved and saved.get('tone') == 'calm'
    assert domain_common.PERSONA_CORE


def test_chat_ssl_context_keeps_verification():
    ctx = main.Api._chat_ssl_context()
    assert ctx is not None
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True
