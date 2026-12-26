# -*- coding: utf-8 -*-
"""一条命令出便携包（v140 统一打包流程）。

用法：
    python build_release.py                     # 构建 + version.json + zip，打印校验信息
    python build_release.py --out <目录>         # 再把 zip 复制到交付目录
    python build_release.py --skip-build        # 只重新写版本号/打包（改过文案时用）
    python build_release.py --notes "更新说明"   # 同时生成 dist/latest.json 发布清单草稿

做的事：杀掉正在跑的鲸鱼娘 → PyInstaller → 写 version.json →
校验 dist/version.json、zip 内 version.json、exe 与 latest.json →
打 鲸鱼娘便携版_<ver>.zip → 打印 zip 大小/SHA-256/exe 大小 → 可选复制。
"""
import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys

import versioning

PET = pathlib.Path(__file__).resolve().parent
DIST = PET / "dist"
APP = DIST / "鲸鱼娘"
SPEC = PET / "whalepet.spec"
PY = sys.executable


def kill_pet():
    try:
        subprocess.run(["taskkill", "/F", "/IM", "鲸鱼娘.exe", "/T"],
                       capture_output=True, timeout=10)
    except Exception:
        pass


def build():
    kill_pet()
    cmd = [PY, "-m", "PyInstaller", str(SPEC), "--noconfirm",
           "--distpath", str(DIST), "--workpath", str(PET / "build")]
    r = subprocess.run(cmd, cwd=str(PET), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(r.stdout[-3000:])
        print(r.stderr[-3000:])
        raise SystemExit("PyInstaller 失败，退出码 %d" % r.returncode)
    tail = [l for l in (r.stdout or "").splitlines() if "Build complete" in l or "Building EXE" in l]
    for l in tail[-3:]:
        print(l)


def version():
    return versioning.read_app_version(PET)


def verify_artifact(zip_path: pathlib.Path, expected_version: str) -> str:
    """确认 dist/version.json 与 zip 内 version.json 都和 APP_VERSION 一致。"""
    info_path = APP / "version.json"
    if not info_path.exists():
        raise SystemExit("缺少构建版本文件：%s" % info_path)
    try:
        info = json.loads(info_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit("version.json 无法解析：%s" % exc) from exc
    dist_version = str(info.get("version") or "")
    if dist_version != expected_version:
        raise SystemExit("dist/version.json=%s，预期 %s" % (dist_version, expected_version))
    package_version = versioning.package_version(zip_path)
    if package_version != expected_version:
        raise SystemExit("zip 内 version.json=%s，预期 %s" % (package_version, expected_version))
    return package_version


def write_release_draft(zip_path: pathlib.Path, expected_version: str, notes: str,
                        released: str = "", repo: str = versioning.DEFAULT_REPO,
                        manifest_out: str = "") -> pathlib.Path:
    """从真实 zip 生成发布清单草稿；仅构建校验通过后调用。"""
    if not str(notes or "").strip():
        raise SystemExit("生成发布清单必须提供 --notes")
    manifest = versioning.build_latest_manifest(
        zip_path, repo=repo, notes=notes, released=released or None,
        version=expected_version)
    destination = pathlib.Path(manifest_out) if manifest_out else (DIST / "latest.json")
    return versioning.write_latest_manifest(manifest, destination)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    ap.add_argument("--skip-build", action="store_true")
    ap.add_argument("--notes", default="", help="发布说明；提供时生成发布清单草稿")
    ap.add_argument("--released", default="", help="发布日期 YYYY-MM-DD，默认今天")
    ap.add_argument("--repo", default=versioning.DEFAULT_REPO, help="GitHub owner/repo")
    ap.add_argument("--manifest-out", default="", help="发布清单输出，默认 dist/latest.json")
    a = ap.parse_args()
    if not a.skip_build:
        build()
    ver = version()
    r = subprocess.run([PY, str(PET / "write_version.py"), "--zip"], cwd=str(PET),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print((r.stdout or "").strip())
    if r.returncode != 0:
        print((r.stderr or "")[-2000:])
        raise SystemExit("write_version.py 失败")
    z = DIST / ("鲸鱼娘便携版_%s.zip" % ver)
    if not z.exists():
        raise SystemExit("zip 没生成：%s" % z)
    package_version = verify_artifact(z, ver)
    h = versioning.sha256_file(z)
    exe = APP / "鲸鱼娘.exe"
    if not exe.exists():
        raise SystemExit("构建产物缺少 exe：%s" % exe)
    latest = versioning.load_latest_manifest(PET / "latest.json")
    print("版本   :", ver)
    print("包版本 :", package_version)
    print("zip    :", z, z.stat().st_size, "bytes")
    print("sha256 :", h)
    print("exe    :", exe.stat().st_size, "bytes")
    print("latest :", latest["version"], "（发布时用 tools/make_latest.py 更新）")
    if str(a.notes or "").strip():
        draft = write_release_draft(z, ver, a.notes, a.released, a.repo, a.manifest_out)
        print("清单草稿:", draft)
    if a.out:
        dst = pathlib.Path(a.out) / z.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(z, dst)
        print("复制到 :", dst)


if __name__ == "__main__":
    main()
