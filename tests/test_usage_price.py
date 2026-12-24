# -*- coding: utf-8 -*-
"""v236：DeepSeek 单价识别、峰谷/缓存分档与用量记录回归。"""
from __future__ import annotations

import datetime
import json

import main


def test_deepseek_peak_window():
    # 2026-12-20 是周日，2026-12-21 是周一
    assert main._deepseek_peak(datetime.datetime(2026, 12, 20, 10, 0)) is False
    assert main._deepseek_peak(datetime.datetime(2026, 12, 21, 8, 59)) is False
    assert main._deepseek_peak(datetime.datetime(2026, 12, 21, 9, 0)) is True
    assert main._deepseek_peak(datetime.datetime(2026, 12, 21, 13, 59)) is False
    assert main._deepseek_peak(datetime.datetime(2026, 12, 21, 14, 0)) is True
    assert main._deepseek_peak(datetime.datetime(2026, 12, 21, 18, 0)) is False


def test_deepseek_flash_price_idle_and_peak():
    usage = {'prompt_tokens': 1000000, 'completion_tokens': 1000000,
             'prompt_tokens_details': {'cached_tokens': 500000}}
    idle = main._deepseek_price('deepseek-flash', usage, datetime.datetime(2026, 12, 20, 10, 0))
    # 空闲：命中 0.02*0.5 + 未命中 1*0.5 + 输出 4*1 = 4.51 元
    assert round(idle, 6) == 4.51
    peak = main._deepseek_price('deepseek-flash', usage, datetime.datetime(2026, 12, 21, 10, 0))
    # 高峰：0.04*0.5 + 2*0.5 + 8*1 = 9.02 元
    assert round(peak, 6) == 9.02


def test_deepseek_pro_alias_and_unknown():
    usage = {'prompt_tokens': 1000000, 'completion_tokens': 0}
    pro = main._deepseek_price('deepseek-v4-pro', usage, datetime.datetime(2026, 12, 20, 10, 0))
    assert round(pro, 6) == 4.5
    assert main._deepseek_price('deepseek-chat', usage,
                                datetime.datetime(2026, 12, 20, 10, 0)) == 1.0
    assert main._deepseek_price('gpt-4o-mini', usage,
                                datetime.datetime(2026, 12, 20, 10, 0)) is None


def test_usage_price_returns_known_for_deepseek():
    usage = {'prompt_tokens': 1000, 'completion_tokens': 1000}
    cost, known = main._usage_price('deepseek-flash', 1000, 1000, usage,
                                    datetime.datetime(2026, 12, 20, 10, 0))
    assert known is True and cost > 0
    cost2, known2 = main._usage_price('mystery-model', 1000, 1000, {},
                                      datetime.datetime(2026, 12, 20, 10, 0))
    assert known2 is False and cost2 == 0.0


def test_usage_record_persists_deepseek_cost_and_unpriced_calls(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'USAGE_FILE', tmp_path / 'usage.json')
    monkeypatch.setattr(main, '_deepseek_peak', lambda when=None: False)
    usage = {'prompt_tokens': 1000000, 'completion_tokens': 1000000,
             'prompt_tokens_details': {'cached_tokens': 500000}}
    r = main._usage_record(usage, 'deepseek-flash')
    assert round(r['cost'], 4) == 4.51
    assert r['unpricedCalls'] == 0
    assert r['models'] == ['deepseek-flash']
    assert r['cached'] == 500000 and r['cacheHitRate'] == 0.5
    day = json.loads((tmp_path / 'usage.json').read_text(encoding='utf-8'))['days'][r['date']]
    assert day['priceKnown'] is True
    assert day['cost'] == 4.51

    r2 = main._usage_record({'prompt_tokens': 100, 'completion_tokens': 10}, 'mystery-model')
    assert r2['unpricedCalls'] == 1
    assert 'mystery-model' in r2['models']


def test_cached_tokens_supports_deepseek_top_level_field():
    details = {'prompt_tokens': 1000000, 'completion_tokens': 1000000,
               'prompt_tokens_details': {'cached_tokens': 500000}}
    top = {'prompt_tokens': 1000000, 'completion_tokens': 1000000,
           'prompt_cache_hit_tokens': 500000, 'prompt_cache_miss_tokens': 500000}
    when = datetime.datetime(2026, 12, 20, 10, 0)
    assert main._deepseek_price('deepseek-flash', top, when) == main._deepseek_price(
        'deepseek-flash', details, when) == 4.51
    # 超过输入或被截断的异常值不会影响未命中部分
    assert round(main._deepseek_price(
        'deepseek-flash', {'prompt_tokens': 100, 'prompt_cache_hit_tokens': 999}, when
    ), 12) == round(100 * 0.02 / 1000000, 12)


def test_usage_record_tracks_cache_hits_and_week_rate(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'USAGE_FILE', tmp_path / 'usage.json')
    monkeypatch.setattr(main, '_deepseek_peak', lambda when=None: False)
    r = main._usage_record(
        {'prompt_tokens': 1000, 'completion_tokens': 100, 'prompt_cache_hit_tokens': 600},
        'deepseek-flash',
    )
    assert r['cached'] == 600
    assert round(r['cacheHitRate'], 4) == 0.6
    assert round(r['week']['cacheHitRate'], 4) == 0.6
    day = json.loads((tmp_path / 'usage.json').read_text(encoding='utf-8'))['days'][r['date']]
    assert day['cached'] == 600
    # 旧记录没有 cached 字段时按 0 处理
    data = json.loads((tmp_path / 'usage.json').read_text(encoding='utf-8'))
    data['days'][r['date']].pop('cached', None)
    (tmp_path / 'usage.json').write_text(json.dumps(data), encoding='utf-8')
    r2 = main._usage_summary()
    assert r2['cached'] == 0 and r2['cacheHitRate'] == 0.0
    assert r2['days'][-1]['cached'] == 0
