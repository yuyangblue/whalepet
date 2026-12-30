# 糯米（WhalePet）

Windows 桌面宠物 + 学习助手：Live2D 糯米住在桌面上，能聊天、记待办、排今晚计划、陪专注、管课表打卡错题，数据全部存在本机 SQLite。

## 功能一览

- **桌宠本体**：Live2D 模型、透明窗口、托盘、拖动、时间与输入栏贴身底栏、小蓝单紧凑面板
- **聊天**：主窗聊天页 + 小蓝单聊天（可放大打开完整聊天平台），消息编辑/分支保留、清空、思考模式
- **学习域**：待办/提醒、今晚计划、专注番茄钟与回顾、课表、打卡、倒数日、错题本、周复盘、长期记忆
- **Agent 工具**：统一 Python 工具路由 + 动作审批中心（写操作先确认再落库），无 Key 也能本地记事
- **设置与维护**：全量导出、脱敏诊断包、声音开关、应用内一键更新
- **数据安全**：SQLite 分域事务 + 版本守卫；静态服务敏感文件黑名单与只读 token

## 技术栈

Tauri 2（Rust 外壳 + Vue 3 / TypeScript / Vite）· Python 3.13 sidecar（PyInstaller onedir）· SQLite（分域存储 + 聊天原文库）

## 从源码构建

```powershell
# Python 3.13 + PyInstaller 6.22.3（推荐 uv 独立解释器）
uv run --python 3.13 --with pyinstaller==6.22.3 python build_sidecar.py --copy-to-tauri

# 前端与安装包（Node 22+，Rust 工具链）
cd tauri
npm ci
npm run build
npm run tauri build
```

便携版免安装启动：解包 `糯米_0.1.0_x64-setup.exe`，用 `启动糯米.bat` 直接运行；数据与安装版共用 `%APPDATA%\WhalePet`。

## 测试

```powershell
uv run --python 3.13 --with pytest python -m pytest
node --test "tests/js/**/*.test.js"
cd tauri
npm run build   # vue-tsc --noEmit && vite build
```

## 更新机制

- 清单：`tauri-latest.json`（`tauriVersion` / `version` / `url` / `sha256` / `size` / `notes`），默认地址见 `tauri_updater.py` 的 `DEFAULT_MANIFEST`，支持 GitHub raw ↔ jsDelivr 镜像回退
- 更新包：NSIS 安装包挂仓库 Releases；下载后校验 SHA-256，由 PowerShell 等待主进程退出、回收 sidecar、robocopy 覆盖并重启
- 应用内入口：设置页「应用更新」卡片，可自定义清单地址、检查更新、一键更新

## 目录速览

| 路径 | 内容 |
| --- | --- |
| `tauri/` | Tauri 外壳、Vue 功能页、小蓝单与桌宠窗、`src-tauri/` Rust 主进程 |
| `study_sidecar.py` / `study_sidecar.spec` / `build_sidecar.py` | Python sidecar 入口、PyInstaller 配置与构建冒烟脚本 |
| `app/` | 应用装配：`study_platform`（共享数据/学习 Hub）、`settings_hub`（设置/导出/诊断/更新） |
| `core/` | 基础设施：文件锁、DPAPI、token 校验、静态服务、事件总线、定价/用量、审批策略、诊断/导出/更新器 |
| `domain/` | 学习域：SQLite 分域存储与业务事务、各 `*_ops.py`、REST/MCP 注册表、课表解析与教务归一化 |
| `chat/` | 聊天与 Agent：聊天发送/历史、工具集与审批执行、主动陪伴节奏、记忆整理 |
| `integrations/` | 插件宿主与运行时、插件/桌宠/QQ/表情包/教务抓取 Hub |
| `tests/` | Python 与 JS 回归测试 |

## 许可

代码 MIT（见 `LICENSE`）；美术素材与第三方运行时另有条款，见 `NOTICE.md` 与 `AUTHORS.md`。个人数据（聊天、密钥、存档）只存本机 `%APPDATA%/WhalePet`，不入库、不上传。
