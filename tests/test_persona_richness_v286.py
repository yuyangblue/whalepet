# -*- coding: utf-8 -*-
"""v286：性格表达层小传更丰富，但注入长度有上限。"""
from __future__ import annotations
from domain import domain_common



def test_persona_extra_is_richer_but_bounded():
    assert domain_common.PERSONA_EXTRA_MAX == 300
    long_text = '口癖与节奏：说话会先停一下\n在意的事：答应的事会记住\n边界：不追问不想说的事\n' + ('陪着你' * 100)
    p = domain_common.persona_norm({'extra': long_text})
    assert len(p['extra']) == domain_common.PERSONA_EXTRA_MAX
    assert p['extra'].startswith('口癖与节奏')
    out, changed = domain_common.persona_apply({'extra': ''}, {'extra': long_text})
    assert changed and len(out['extra']) == domain_common.PERSONA_EXTRA_MAX
