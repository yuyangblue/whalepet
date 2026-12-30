# -*- coding: utf-8 -*-
"""跨进程文件锁与并发写测试。

- 用 3 个独立子进程各对同一计数文件 +50，验证 InterProcessLock 能跨进程串行（无丢更新）。
- 用多线程并发调用 pet_hub 换装写，验证 data.json 始终是合法 JSON。
"""
import json
import subprocess
import sys
import textwrap
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_lock_serializes_processes(tmp_path):
    lock = tmp_path / "n.lock"
    data = tmp_path / "n.txt"
    data.write_text("0", encoding="utf-8")
    script = textwrap.dedent(
        f"""
        import sys
        sys.path.insert(0, {str(ROOT)!r})
        from pathlib import Path
        from core.file_lock import InterProcessLock
        lock = {str(lock)!r}
        data = Path({str(data)!r})
        for _ in range(50):
            with InterProcessLock(lock):
                cur = int(data.read_text(encoding="utf-8") or "0")
                data.write_text(str(cur + 1), encoding="utf-8")
        """
    )
    procs = [subprocess.Popen([sys.executable, "-c", script]) for _ in range(3)]
    for proc in procs:
        proc.wait(timeout=60)
    assert all(proc.returncode == 0 for proc in procs)
    assert int(data.read_text(encoding="utf-8")) == 150


def test_pet_hub_concurrent_writes_stay_valid(tmp_path):
    from integrations.pet_hub import PetHub
    (tmp_path / "data.json").write_text("{}", encoding="utf-8")
    hub = PetHub(tmp_path, "secret")
    auth = {"X-Study-Token": "secret"}
    errors = []

    def worker(index):
        try:
            for step in range(15):
                body = json.dumps({"theme": f"t{index}_{step}"}).encode()
                status, _, _payload = hub.handle(
                    "POST", "/api/pet/wardrobe", body=body, headers=auth)
                if status != 200:
                    errors.append(f"status {status}")
        except Exception as exc:  # noqa: BLE001
            errors.append(repr(exc))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors
    data = json.loads((tmp_path / "data.json").read_text(encoding="utf-8"))
    assert "theme" in data
    assert (tmp_path / "data.json.lock").exists()


def test_pet_hub_cross_process_writes_keep_both_fields(tmp_path):
    """两个独立进程分别写 theme 与 wear，验证跨进程锁不丢字段、不撕裂。"""
    (tmp_path / "data.json").write_text("{}", encoding="utf-8")
    script = textwrap.dedent(
        f"""
        import json, sys
        sys.path.insert(0, {str(ROOT)!r})
        from integrations.pet_hub import PetHub
        hub = PetHub({str(tmp_path)!r}, "secret")
        auth = {{"X-Study-Token": "secret"}}
        field = sys.argv[1]
        for step in range(20):
            patch = {{"theme": "t" + str(step)}} if field == "theme" else {{
                "wear": {{"eye": "e" + str(step), "head": [], "hand": "", "scene": ""}}
            }}
            status, _, _ = hub.handle(
                "POST", "/api/pet/wardrobe", body=json.dumps(patch).encode(), headers=auth)
            if status != 200:
                sys.exit(1)
        """
    )
    procs = [subprocess.Popen([sys.executable, "-c", script, field])
             for field in ("theme", "wear")]
    for proc in procs:
        assert proc.wait(timeout=60) == 0
    data = json.loads((tmp_path / "data.json").read_text(encoding="utf-8"))
    assert str(data.get("theme") or "").startswith("t")
    assert str((data.get("wear") or {}).get("eye") or "").startswith("e")
