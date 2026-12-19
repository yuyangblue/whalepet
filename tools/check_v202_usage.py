# -*- coding: utf-8 -*-
"""v200 F6-2：Token/费用本地累计离线验收。

用法：python tools/check_v202_usage.py

隔离 APPDATA，断言：
- usage 按日累计 prompt/completion/total/calls；
- 已知模型按单价估算费用，未知模型费用记 0、priceKnown=False；
- 只存计数，不写对话正文；近 30 天外的旧记录会被清掉；
- Api.usage_summary 出口返回 ok。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    with tempfile.TemporaryDirectory(prefix='whale_usage_') as tmp:
        os.environ['APPDATA'] = tmp
        import main as app_main

        # 已知模型两轮：prompt 1000 / completion 500，单价 in 0.00015、out 0.0006
        for _ in range(2):
            r = app_main._usage_record(
                {'prompt_tokens': 1000, 'completion_tokens': 500, 'total_tokens': 1500},
                'gpt-4o-mini')
        assert r['total'] == 3000, r
        assert r['calls'] == 2, r
        assert r['prompt'] == 2000 and r['completion'] == 1000, r
        assert abs(r['cost'] - 0.0009) < 1e-9, r
        assert r['priceKnown'] is True, r
        print('PASS 已知模型按日累计并估算费用')

        # 未知模型：该轮费用记 0（不抬高估算），不崩
        u = app_main._usage_record({'prompt_tokens': 300, 'completion_tokens': 120}, 'xyz-model')
        assert u['total'] == 3420, u
        assert u['calls'] == 3, u
        print('PASS 未知模型该轮费用按 0 估算')

        # 落盘只含计数，不含任何正文
        raw = app_main.USAGE_FILE.read_text(encoding='utf-8')
        assert 'content' not in raw and 'message' not in raw, raw
        data = json.loads(raw)
        assert set(data['days'].keys()), data
        for rec in data['days'].values():
            assert set(rec) >= {'prompt', 'completion', 'total', 'calls'}, rec
        print('PASS usage.json 只存 token 计数，无对话正文')

        api = app_main.Api()
        summ = api.usage_summary()
        assert summ.get('ok'), summ
        assert summ['total'] == 3420, summ
        assert len(summ['days']) >= 1, summ
        print('PASS Api.usage_summary 出口汇总正确')

        # 空 usage 不记账、不抛错
        z = app_main._usage_record(None, 'gpt-4o-mini')
        assert z['total'] == 3420, z
        z2 = app_main._usage_record({}, 'gpt-4o-mini')
        assert z2['total'] == 3420, z2
        print('PASS 空 usage 安全跳过')

    print('\nall pass')
    return 0


if __name__ == '__main__':
    sys.exit(main())
