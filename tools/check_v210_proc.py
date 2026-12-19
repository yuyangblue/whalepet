# -*- coding: utf-8 -*-
"""v210 进程中心离线自检：同步执行 / 非零退出 / 超时后台化 / 列表日志 / 停树 / 坏目录。"""
import pathlib
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from proc_manager import ProcManager  # noqa: E402


def main():
    pm = ProcManager(log_dir=tempfile.mkdtemp(prefix='whale_v210_proc_'))

    r = pm.run_sync("Write-Output 'hello-v210'", timeout=20)
    print('[1] sync ok=%s code=%s out=%r' % (r['ok'], r.get('exit_code'), (r.get('output') or '')[-120:]))
    assert r['ok'] and 'hello-v210' in (r.get('output') or ''), r

    r2 = pm.run_sync("exit 3", timeout=10)
    print('[2] nonzero ok=%s code=%s' % (r2['ok'], r2.get('exit_code')))
    assert (not r2['ok']) and r2.get('exit_code') == 3, r2

    r3 = pm.run_sync("Start-Sleep -Seconds 30", timeout=2)
    print('[3] timeout-background bg=%s tid=%s pid=%s' % (r3.get('background'), r3.get('task_id'), r3.get('pid')))
    assert r3.get('background') and r3.get('task_id'), r3
    tid = r3['task_id']
    time.sleep(0.6)

    lst = pm.list_tasks()
    print('[4] list running=%s ids=%s' % (lst['running'], [i['id'] for i in lst['items'][:5]]))
    assert any(i['id'] == tid and i['status'] == 'running' for i in lst['items']), lst

    lg = pm.logs(tid, 20)
    print('[5] logs ok=%s status=%s mem=%s cpu=%s' % (lg['ok'], lg.get('status'), lg.get('mem_mb'), lg.get('cpu_percent')))
    assert lg['ok'] and lg['status'] == 'running', lg

    st = pm.stop(tid)
    print('[6] stop ok=%s %s' % (st['ok'], st.get('summary')))
    assert st['ok'], st
    time.sleep(1.0)
    after = pm.logs(tid)
    print('[7] after stop status=%s code=%s' % (after.get('status'), after.get('exit_code')))
    assert after.get('status') in ('stopped', 'exited'), after

    r4 = pm.run_sync("Write-Output x", cwd="Z:/definitely/no/such/dir", timeout=5)
    print('[8] bad cwd ok=%s summary=%s' % (r4['ok'], r4.get('summary')))
    assert not r4['ok'], r4

    r5 = pm.start("Start-Sleep -Seconds 30")
    print('[9] start bg ok=%s tid=%s' % (r5['ok'], r5.get('task_id')))
    assert r5['ok'] and r5['task_id'], r5
    assert pm.stop(r5['task_id'])['ok']

    print('PROC_CHECK_OK')


if __name__ == '__main__':
    main()
