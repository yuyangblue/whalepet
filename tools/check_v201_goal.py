# -*- coding: utf-8 -*-
"""v200 F1：目标接进「安排今晚」离线验收。

用法：python tools/check_v201_goal.py

隔离 APPDATA 起 Api（不开窗），断言：
- plan_draft 把目标未完成步骤排进候选，块带 source=goal / goalId / stepIndex；
- plan_apply 写入的待办保留 goalId/stepIndex；
- 勾掉挂目标步骤的待办，联动把该步标完成；全部步骤走完只在摘要提示归档，不改目标状态；
- 同一 op_id 重放幂等。
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class FakeWindow:
    def __init__(self, value):
        self.value = value
        self.calls = []

    def evaluate_js(self, js):
        self.calls.append(js)
        return self.value


def today_key():
    return time.strftime('%Y-%m-%d')


def main() -> int:
    with tempfile.TemporaryDirectory(prefix='whale_f1_') as tmp:
        os.environ['APPDATA'] = tmp
        import main as app_main

        api = app_main.Api()
        win = FakeWindow({'ok': True, 'summary': 'ok'})
        api._window = win

        g = api._run_tool('goal_add', {'title': '高数期末', 'why': '期末过',
                                       'steps': ['刷真题', '整理错题']}, win)
        if g.get('need_approve'):
            g = api.action_apply(g.get('action_id') or g.get('token'), True)
        assert g.get('ok'), g
        goals = api._domain_store.read_domain('goals', [])
        assert len(goals) == 1, goals
        gid = goals[0]['id']

        d = api.plan_draft({})
        assert d.get('ok'), d
        blocks = d.get('blocks') or []
        assert blocks, blocks
        goal_blocks = [b for b in blocks if b.get('source') == 'goal']
        assert goal_blocks, blocks
        b0 = goal_blocks[0]
        assert b0.get('goalId') == gid and b0.get('stepIndex') == 0, b0
        print('PASS 草案包含目标步骤，块带 goalId/stepIndex')

        pa = api._run_tool('plan_apply', {'date': today_key(), 'blocks': blocks}, win)
        pa_id = pa.get('action_id') or pa.get('token')
        assert pa.get('need_approve') and pa_id, pa
        aa = api.action_apply(pa_id, True)
        assert aa.get('ok'), aa

        todos = api._domain_store.read_domain('todos', [])
        linked = [t for t in todos if t.get('goalId') == gid]
        assert linked, todos
        assert {t.get('stepIndex') for t in linked} == {0, 1}, linked
        print('PASS 计划写入保留目标步骤关联')

        # 勾掉第一步：联动标步骤完成；第二步仍未完成；目标状态不自动改
        td = api._run_tool('todo_done', {'id': linked[0]['id']}, win)
        td_id = td.get('action_id') or td.get('token')
        assert td.get('need_approve') and td_id, td
        aa2 = api.action_apply(td_id, True)
        assert aa2.get('ok'), aa2
        goals = api._domain_store.read_domain('goals', [])
        steps = goals[0]['steps']
        assert steps[0].get('done') is True, steps
        assert steps[1].get('done') is False, steps
        assert goals[0].get('status') == 'active', goals[0]
        res1 = aa2.get('result') or {}
        hint1 = (aa2.get('summary') or '') + str((res1.get('data') or {}).get('goalHint') or '')
        assert '归档' not in hint1, aa2
        print('PASS 勾待办联动标步骤完成；首步完成不出归档提示')

        # 勾掉第二步：全完成，摘要提示归档，状态仍不自动改
        td2 = api._run_tool('todo_done', {'id': linked[1]['id']}, win)
        td2_id = td2.get('action_id') or td2.get('token')
        aa3 = api.action_apply(td2_id, True)
        assert aa3.get('ok'), aa3
        goals = api._domain_store.read_domain('goals', [])
        steps = goals[0]['steps']
        assert all(s.get('done') for s in steps), steps
        assert goals[0].get('status') == 'active', goals[0]
        res3 = aa3.get('result') or {}
        hint3 = (aa3.get('summary') or '') + str((res3.get('data') or {}).get('goalHint') or '')
        assert '归档' in hint3, aa3
        print('PASS 全步骤完成只提示归档，不自动改目标状态')

        # 幂等：重复 apply 同一个 action_id 不再插待办
        before = len(api._domain_store.read_domain('todos', []))
        replay = api.action_apply(pa_id, True)
        assert replay.get('ok'), replay
        after = len(api._domain_store.read_domain('todos', []))
        assert after == before, (before, after)
        print('PASS plan_apply op_id 重放幂等')

    print('\nall pass')
    return 0


if __name__ == '__main__':
    sys.exit(main())
