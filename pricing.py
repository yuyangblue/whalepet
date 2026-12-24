# -*- coding: utf-8 -*-
"""模型计价表与纯计算函数（从 main.py 抽出，便于维护/测试）。

DeepSeek 单价来自官网 2026-12-20 的「模型 & 价格」页：
https://api-docs.deepseek.com/zh-cn/quick_start/pricing/
单位人民币元 / 1M tokens；北京时间工作日 9:00-12:00、14:00-18:00 为高峰，
其余时段（含周末）为空闲价（高峰的一半），缓存命中的输入单独计价。
"""
from __future__ import annotations

import datetime
from typing import Any, Callable, Dict, Optional, Tuple

# 旧版 GPT 表：每 1k token（元，估算用）
USAGE_PRICE: Dict[str, Dict[str, float]] = {
    'gpt-4o-mini': {'in': 0.00015, 'out': 0.0006},
    'gpt-4o': {'in': 0.005, 'out': 0.015},
    'gpt-3.5-turbo': {'in': 0.0005, 'out': 0.0015},
}

# DeepSeek 官方价：每 1M token（元）
DEEPSEEK_PRICE: Dict[str, Dict[str, Dict[str, float]]] = {
    'deepseek-flash': {
        'idle': {'hit': 0.02, 'miss': 1.0, 'out': 4.0},
        'peak': {'hit': 0.04, 'miss': 2.0, 'out': 8.0},
    },
    'deepseek-v4-pro': {
        'idle': {'hit': 0.15, 'miss': 4.5, 'out': 13.5},
        'peak': {'hit': 0.30, 'miss': 9.0, 'out': 27.0},
    },
}

# 旧名/别名按当前 Flash 档估算
DEEPSEEK_ALIAS: Dict[str, str] = {
    'deepseek-v4-flash': 'deepseek-flash',
    'deepseek-v4-flash-vision-exp': 'deepseek-flash',
    'deepseek-chat': 'deepseek-flash',
    'deepseek-reasoner': 'deepseek-flash',
}


def deepseek_peak(when: Optional[datetime.datetime] = None) -> bool:
    """北京时间峰谷判断；naive datetime 直接当北京时间。"""
    if when is None:
        try:
            from zoneinfo import ZoneInfo
            when = datetime.datetime.now(ZoneInfo('Asia/Shanghai'))
        except Exception:
            when = datetime.datetime.now()
    elif when.tzinfo is not None:
        try:
            from zoneinfo import ZoneInfo
            when = when.astimezone(ZoneInfo('Asia/Shanghai'))
        except Exception:
            pass
    return when.weekday() < 5 and ((9 <= when.hour < 12) or (14 <= when.hour < 18))


def cached_tokens_of(usage: Dict[str, Any], prompt_tokens: int = 0) -> int:
    """提取缓存命中输入 token，兼容 OpenAI 风格 details 与 DeepSeek 顶层字段。"""
    if not isinstance(usage, dict):
        return 0
    cached = 0
    details = usage.get('prompt_tokens_details')
    if isinstance(details, dict):
        try:
            cached = int(details.get('cached_tokens') or 0)
        except Exception:
            cached = 0
    if cached <= 0:
        for key in ('prompt_cache_hit_tokens', 'cache_hit_tokens', 'cached_tokens'):
            try:
                val = int(usage.get(key) or 0)
            except Exception:
                val = 0
            if val > 0:
                cached = val
                break
    try:
        pt = max(0, int(prompt_tokens or 0))
    except Exception:
        pt = 0
    cached = max(0, cached)
    return min(cached, pt) if pt else cached


def deepseek_price(model: str, usage: Dict[str, Any], when: Optional[datetime.datetime] = None,
                   price_table: Optional[dict] = None, alias_table: Optional[dict] = None,
                   peak_fn: Optional[Callable] = None) -> Optional[float]:
    """返回 DeepSeek 本轮费用（元）；非 DeepSeek 模型返回 None。"""
    table = price_table if price_table is not None else DEEPSEEK_PRICE
    aliases = alias_table if alias_table is not None else DEEPSEEK_ALIAS
    name = str(model or '').lower().strip()
    key = aliases.get(name, name)
    if 'v4-pro' in name:
        key = 'deepseek-v4-pro'
    if key not in table:
        return None
    band = 'peak' if (peak_fn or deepseek_peak)(when) else 'idle'
    p = table[key].get(band) or table[key]['idle']
    try:
        pt = int(usage.get('prompt_tokens') or 0)
        ct = int(usage.get('completion_tokens') or 0)
    except Exception:
        pt = ct = 0
    cached = cached_tokens_of(usage, pt)
    miss = max(0, pt - cached)
    return cached / 1000000.0 * p['hit'] + miss / 1000000.0 * p['miss'] + ct / 1000000.0 * p['out']


def usage_price(model: str, pt: int, ct: int, usage: Optional[dict] = None,
                when: Optional[datetime.datetime] = None,
                gpt_price: Optional[dict] = None, ds_price: Optional[dict] = None,
                ds_alias: Optional[dict] = None,
                peak_fn: Optional[Callable] = None) -> Tuple[float, bool]:
    """返回 (费用, 是否已知单价)。"""
    cost = deepseek_price(model, usage or {}, when, ds_price, ds_alias, peak_fn)
    if cost is not None:
        return cost, True
    price = (gpt_price if gpt_price is not None else USAGE_PRICE).get(
        str(model or '').lower().strip())
    if not price:
        return 0.0, False
    return pt / 1000 * price['in'] + ct / 1000 * price['out'], True
