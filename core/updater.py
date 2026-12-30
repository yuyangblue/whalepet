# -*- coding: utf-8 -*-
"""鲸鱼娘 · 便携包更新器（v193 从 main.py 拆出）。

负责版本号比较、下载镜像回退、更新包解压校验，以及生成并拉起
「等旧进程退出 -> robocopy 覆盖 -> 重启」的 PowerShell。
更新目录由调用方注入，模块自身不读全局存档路径。
"""
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path


def _install_dir() -> Path:
    '''程序目录（exe 所在）；源码运行时是 main.py 所在目录。'''

    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent

def _ver_key(v):
    '''把 v108 / 108 / 1.2.3 统一成可比较的元组。'''

    nums = re.findall('\\d+', str(v or ''))
    if nums:
        return tuple((int(x) for x in nums[:3]))
    return (0,)

def _url_mirrors(url: str) -> list:
    '''同一个清单的两条路：raw.githubusercontent.com ↔ jsDelivr 镜像。

    本机到 GitHub 的 TLS 偶发 SSLEOFError（下载和 API 都会中招），
    每天静默查版本不能因为一条路断了就永远查不到，所以两边互相兜。
    本地文件、自定义地址原样返回。'''

    u = str(url or '').strip()
    cands = [u]
    try:
        m = re.match('https?://raw\\.githubusercontent\\.com/([^/]+)/([^/]+)/([^/]+)/(.+)', u)
        if m:
            cands.append(f'https://cdn.jsdelivr.net/gh/{m.group(1)!s}/{m.group(2)!s}@{m.group(3)!s}/{m.group(4)!s}')
        m2 = re.match('https?://cdn\\.jsdelivr\\.net/gh/([^/]+)/([^/@]+)@([^/]+)/(.+)', u)
        if m2:
            cands.append(f'https://raw.githubusercontent.com/{m2.group(1)!s}/{m2.group(2)!s}/{m2.group(3)!s}/{m2.group(4)!s}')
    except Exception:
        pass
    return [c for c in dict.fromkeys(cands) if c]

def _read_pkg_version(root: Path) -> str:
    for p in root / 'version.json', root / '_internal' / 'version.json':
        try:
            if p.exists():
                return str(json.loads(p.read_text(encoding='utf-8')).get('version') or '')
        except Exception:
            continue
    return ''

def _pkg_root(root: Path):
    '''zip 里有时多套一层文件夹，这里找出真正带 exe 的那层。'''

    if (root / '鲸鱼娘.exe').exists():
        return root
    try:
        for p in root.iterdir():
            if not p.is_dir():
                continue
            if not (p / '鲸鱼娘.exe').exists():
                continue
            return p
        return
    except Exception:
        return

def stage_pkg(zip_path: Path, stage_dir: Path):
    '''解压更新包到 staging 并校验，返回给前端的描述。'''

    try:
        if not zip_path or not zip_path.exists():
            return {'ok': False, 'err': '找不到这个更新包'}
        if zip_path.stat().st_size < 1048576:
            return {'ok': False, 'err': '包只有 %d KB，不像完整安装包（应该十几 MB）' % max(1, zip_path.stat().st_size // 1024)}
        shutil.rmtree(stage_dir, ignore_errors=True)
        stage_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(str(zip_path)) as z:
            for n in z.namelist():
                if n.startswith('/') or '..' in Path(n).parts:
                    return {'ok': False, 'err': '包里有可疑路径，已拒绝'}
            z.extractall(str(stage_dir))
        root = _pkg_root(stage_dir)
        if root is None:
            return {'ok': False, 'err': '包里没找到「鲸鱼娘.exe」，确认选的是便携版 zip'}
        if not (root / '_internal').exists():
            return {'ok': False, 'err': '包不完整（缺 _internal 目录），重新下一次'}
        files = [f for f in root.rglob('*') if f.is_file()]
        return {'ok': True, 'version': _read_pkg_version(root) or '未知版本', 'size': sum(f.stat().st_size for f in files), 'count': len(files), 'root': str(root)}
    except zipfile.BadZipFile:
        return {'ok': False, 'err': '这不是一个有效的 zip'}
    except Exception as e:
        return {'ok': False, 'err': f'解包失败：{e!r}'}

UPD_PS1 = '\nparam([int]$ProcId,[string]$Stage,[string]$Target,[string]$Exe,[string]$Log)\n$ErrorActionPreference = "Continue"\n# 结果日志只留一行最终结论（前端按首行 OK/FAIL 判断）；过程记到 trace 里便于排查。\n$Trace = Join-Path (Split-Path -Parent $Log) "apply_trace.txt"\nfunction Trace([string]$s) { try { Add-Content -LiteralPath $Trace -Value $s -Encoding UTF8 } catch {} }\nfunction Verdict([string]$s) { try { Set-Content -LiteralPath $Log -Value $s -Encoding UTF8 } catch {} }\ntry {\n  Trace ("START " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss") + " pid=" + $ProcId)\n  # 等旧进程真的退出：它退出前 _internal 里的 dll 还锁着，抢着覆盖会失败。\n  # 这里用轮询而不是 Wait-Process -Timeout，免得撞上 PowerShell 版本差异。\n  $waited = 0.0\n  while ($waited -lt 90) {\n    if (-not (Get-Process -Id $ProcId -ErrorAction SilentlyContinue)) { break }\n    Start-Sleep -Milliseconds 400\n    $waited += 0.4\n  }\n  Trace ("old gone after " + [math]::Round($waited, 1) + "s")\n  Start-Sleep -Milliseconds 800\n  $ok = $false; $code = 0\n  for ($i = 0; $i -lt 8; $i++) {\n    robocopy $Stage $Target /E /R:2 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null\n    $code = $LASTEXITCODE\n    Trace ("robocopy try " + ($i + 1) + " -> " + $code)\n    if ($code -lt 8) { $ok = $true; break }\n    Start-Sleep -Seconds 2\n  }\n  if ($ok) { Verdict ("OK " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss")) }\n  else     { Verdict ("FAIL robocopy=" + $code) }\n  if ($ok) { Start-Process -FilePath $Exe -WorkingDirectory $Target }\n  if ($ok) {\n    Remove-Item -LiteralPath $Stage -Recurse -Force -ErrorAction SilentlyContinue\n    # staging 目录本身也顺手清掉，别在 update 里留个空壳\n    $parent = Split-Path -Parent $Stage\n    if ($parent -and (Test-Path -LiteralPath $parent) -and -not (Get-ChildItem -LiteralPath $parent -Force -ErrorAction SilentlyContinue)) {\n      Remove-Item -LiteralPath $parent -Force -ErrorAction SilentlyContinue\n    }\n  }\n  Trace "DONE"\n} catch {\n  Trace ("ERROR " + $_.Exception.Message)\n  Verdict ("ERROR " + $_.Exception.Message)\n} finally {\n  Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue\n}\n'

def apply_update(root: Path, upd_dir: Path, target: Path = None, pid: int = None) -> dict:
    '''写一份「等进程退出 → 覆盖 → 重启」的 PowerShell，并以脱离进程方式拉起。'''

    target = Path(target) if target else _install_dir()
    exe = target / '鲸鱼娘.exe'
    if not exe.exists():
        return {'ok': False, 'err': '当前目录里没有 鲸鱼娘.exe，像是源码运行，不能自更新'}
    upd_dir.mkdir(parents=True, exist_ok=True)
    ps = upd_dir / 'apply_update.ps1'
    ps.write_text(UPD_PS1.strip() + '\n', encoding='utf-8-sig')
    log = upd_dir / 'last_result.txt'
    try:
        log.unlink()
    except Exception:
        pass
    ps_exe = Path(os.environ.get('SystemRoot', 'C:\\Windows')) / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    if not ps_exe.exists():
        ps_exe = Path('powershell.exe')
    try:
        subprocess.Popen([str(ps_exe), '-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', str(ps), '-ProcId', str(pid if pid is not None else os.getpid()), '-Stage', str(root), '-Target', str(target), '-Exe', str(exe), '-Log', str(log)], creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 134217728) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 512), close_fds=True)
    except Exception as e:
        return {'ok': False, 'err': f'起不来更新程序：{e!r}'}
    return {'ok': True}
