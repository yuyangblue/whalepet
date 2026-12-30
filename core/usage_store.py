# -*- coding: utf-8 -*-
"""用量落盘与汇总：只存 token 计数，不存对话正文（从 main.py 抽出）。

依赖通过实例属性/参数注入，main.py 里保留薄转发层，因此现有测试里
monkeypatch main.USAGE_FILE / main._deepseek_peak 仍然生效。
"""
from __future__ import annotations

import datetime
import json
import os
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from core.pricing import deepseek_peak, usage_price, cached_tokens_of


class UsageStore:
    def __init__(self, file, lock, keep_days: int, gpt_price: dict,
                 ds_price: dict, ds_alias: dict):
        self.file = Path(file)
        self.lock = lock
        self.keep_days = int(keep_days)
        self.gpt_price = gpt_price
        self.ds_price = ds_price
        self.ds_alias = ds_alias

    def load(self) -> dict:
        try:
            if self.file.exists():
                raw = json.loads(self.file.read_text(encoding='utf-8'))
                if isinstance(raw, dict) and isinstance(raw.get('days'), dict):
                    return raw
        except Exception:
            pass
        return {'days': {}}

    def price(self, model: str, pt: int, ct: int, usage: Optional[dict] = None,
              when: Optional[datetime.datetime] = None,
              peak_fn: Optional[Callable] = None):
        return usage_price(model, pt, ct, usage, when, self.gpt_price,
                           self.ds_price, self.ds_alias, peak_fn or deepseek_peak)

    def record(self, usage: Any, model: str = '', price_fn: Optional[Callable] = None) -> dict:
        """把一轮响应的 token 计入当天；返回当天汇总。"""
        usage = usage if isinstance(usage, dict) else {}
        try:
            pt = int(usage.get('prompt_tokens') or 0)
            ct = int(usage.get('completion_tokens') or 0)
            tt = int(usage.get('total_tokens') or (pt + ct))
            cached = cached_tokens_of(usage, pt)
        except Exception:
            pt = ct = tt = cached = 0
        if pt <= 0 and ct <= 0 and tt <= 0:
            return self.summary()
        cost, known = (price_fn or self.price)(model, pt, ct, usage)
        today = time.strftime('%Y-%m-%d')
        with self.lock:
            data = self.load()
            days = data['days']
            cutoff = (datetime.datetime.now() - datetime.timedelta(
                days=self.keep_days)).date().isoformat()
            for k in [k for k in days if k < cutoff]:
                days.pop(k, None)
            rec = days.setdefault(today, {'prompt': 0, 'completion': 0, 'total': 0,
                                          'cached': 0, 'calls': 0, 'cost': 0.0})
            rec['prompt'] += pt
            rec['completion'] += ct
            rec['total'] += tt
            rec['cached'] = int(rec.get('cached') or 0) + cached
            rec['calls'] += 1
            rec['cost'] = round(float(rec.get('cost') or 0) + cost, 6)
            rec['priceKnown'] = bool(rec.get('priceKnown') or known)
            if not known:
                rec['unpricedCalls'] = int(rec.get('unpricedCalls') or 0) + 1
            models = rec.setdefault('models', [])
            nm = str(model or '').strip().lower()
            if nm and nm not in models and len(models) < 8:
                models.append(nm)
            self.file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.file.with_suffix('.json.tmp')
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
            os.replace(tmp, self.file)
        return self.summary()

    def summary(self) -> dict:
        data = self.load()
        days = data['days']
        today_d = datetime.date.today()
        today = today_d.isoformat()
        rec = days.get(today) or {'prompt': 0, 'completion': 0, 'total': 0, 'cached': 0,
                                  'calls': 0, 'cost': 0.0, 'priceKnown': False}

        def _rate(cached, prompt):
            try:
                c, p = int(cached or 0), int(prompt or 0)
                return round(c / p, 4) if p > 0 else 0.0
            except Exception:
                return 0.0

        def _empty():
            return {'prompt': 0, 'completion': 0, 'total': 0, 'cached': 0, 'calls': 0,
                    'cost': 0.0, 'unpricedCalls': 0}

        week_start = (today_d - datetime.timedelta(days=6)).isoformat()
        week = _empty()
        week_known = False
        for k, v in days.items():
            if week_start <= k <= today and isinstance(v, dict):
                for fld in ('prompt', 'completion', 'total', 'cached', 'calls', 'unpricedCalls'):
                    week[fld] += int(v.get(fld) or 0)
                week['cost'] += float(v.get('cost') or 0)
                week_known = week_known or bool(v.get('priceKnown'))
        week['cost'] = round(week['cost'], 4)
        week['cacheHitRate'] = _rate(week.get('cached'), week.get('prompt'))
        cached_today = int(rec.get('cached') or 0)
        return {'date': today, 'prompt': rec.get('prompt', 0), 'completion': rec.get('completion', 0),
                'total': rec.get('total', 0), 'cached': cached_today,
                'cacheHitRate': _rate(cached_today, rec.get('prompt', 0)),
                'calls': rec.get('calls', 0),
                'cost': round(float(rec.get('cost') or 0), 4), 'priceKnown': bool(rec.get('priceKnown')),
                'unpricedCalls': int(rec.get('unpricedCalls') or 0),
                'models': list(rec.get('models') or []),
                'weekStart': week_start, 'weekEnd': today,
                'week': week, 'weekPriceKnown': week_known,
                'days': [{'date': k, 'prompt': v.get('prompt', 0), 'completion': v.get('completion', 0),
                          'total': v.get('total', 0), 'cached': int(v.get('cached') or 0),
                          'cacheHitRate': _rate(v.get('cached'), v.get('prompt')),
                          'calls': v.get('calls', 0),
                          'cost': round(float(v.get('cost') or 0), 4),
                          'unpricedCalls': int(v.get('unpricedCalls') or 0)}
                         for k, v in sorted(days.items())]}


def merge_stream_usage(holder: dict, obj: Any) -> dict:
    """从 SSE chunk 提取 usage，后到的覆盖前者（holder 原地更新）。"""
    if isinstance(holder, dict) and isinstance(obj, dict):
        u = obj.get('usage')
        if isinstance(u, dict) and u:
            holder.clear()
            holder.update(u)
    return holder
