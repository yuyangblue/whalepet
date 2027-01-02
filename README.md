# 糯米（WhalePet）

Windows 桌面宠物 + 学习助手：Live2D 糯米住在桌面上，能聊天、记待办、排今晚计划、陪专注、管课表打卡错题，数据全部存在本机 SQLite。

> 平台说明：当前仅支持 **Windows 10/11 x64**（Tauri NSIS 安装包 + Windows 透明桌宠窗 + DPAPI 密钥保护 + PowerShell 自更新）；macOS / Linux 未做适配。

## 功能一览

- **桌宠本体**：Live2D 模型、透明窗口、托盘、拖动、时间与输入栏贴身底栏、小蓝单紧凑面板
- **聊天**：主窗聊天页 + 小蓝单聊天（可放大打开完整聊天平台），消息编辑/分支保留、清空、思考模式；没配 API Key 时糯米会发引导气泡，点链接直达设置；输入条模型下拉旁还有内置的模型配置小框
- **学习域**：待办/提醒、今晚计划、专注番茄钟与回顾、课表、打卡、倒数日、错题本、周复盘、长期记忆
- **Agent 工具**：统一 Python 工具路由 + 动作审批中心（写操作先确认再落库），无 Key 也能本地记事
- **设置与维护**：主窗「设置」页集中放模型与连接（Key/接口地址/测一下）、陪伴节奏（含主动找我总开关）、对话设置、休息提醒、权限设置、定时任务、文件与搜索、备份与诊断、应用更新、开机自启、提示音开关；学习平台设置只留手账外观与数据备份
- **提醒与插件**：邮件提醒常驻右下角直到点开看详情/手动关闭，详情列出新邮件发件人与主题；插件页统一改开关/参数/密钥，并展示运行状态与最近日志（出错原因）；学习平台首次打开有「今天从哪开始」的新手指引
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

便携版免安装启动：解包 `糯米_0.2.2_x64-setup.exe`，用 `启动糯米.bat` 直接运行；数据与安装版共用 `%APPDATA%\WhalePet`。

版本号来源：Python 侧 `core/version.py` 的 `APP_VERSION`，前端与安装包见 `tauri/package.json`、`tauri/src-tauri/tauri.conf.json`、`Cargo.toml`；测试会校验四处一致且不允许停留在 `0.1.0`。每次发版必须递增版本号，否则「检查更新」会永远显示已是最新。

## 测试

```powershell
# Python 后端回归
uv run --python 3.13 --with pytest python -m pytest
node --test "tests/js/**/*.test.js"
# 前端：类型检查 + 打包
cd tauri
npm run build             # vue-tsc --noEmit && vite build
# 前端：真实 DOM 组件测试（Vitest + @vue/test-utils + happy-dom）
npm test                  # vitest run：设置页、聊天页引导/模型小框、邮件提醒、提示音开关
```

- `tests/*.py` 里既有后端行为测试，也有对源码/样式的轻量断言；真正的组件渲染与交互（点击、输入、弹窗、计时器）在 `tauri/tests/*.test.ts` 覆盖，样式坏了或交互回归会被这些渲染测试抓到。
- 测试用的两个前端目录互相独立：`tauri/src`（Vue SFC + `star-*.css`）与 `tauri/public/study` + `study.css/theme.css/study-settings.css`（独立学习平台原生 ES 模块）。

## 更新机制

- 清单：`tauri-latest.json`（`tauriVersion` / `version` / `url` / `sha256` / `size` / `notes` / `changelog` / `signature`），默认地址见 `tauri_updater.py` 的 `DEFAULT_MANIFEST`，支持 GitHub raw ↔ jsDelivr 镜像回退
- 清单签名：发布清单用 RSA-2048（PKCS#1 v1.5 + SHA-256）私钥签名，公钥内置在 `core/tauri_updater.py`；远程清单必须验签通过才会被接受，本地文件（`file:` 或盘符路径）用于离线测试可免签。签名/验签工具见 `sign_release.py`（私钥不入库，单独保管）
- 更新包：NSIS 安装包挂仓库 Releases；下载后校验 SHA-256，由 PowerShell 等待主进程退出、回收 sidecar、静默执行安装包 `/S` 并重新拉起主程序（也兼容旧的可携带 zip 包：解压暂存 + robocopy 覆盖重启）
- 应用内入口：主窗「设置 → 应用更新」卡片（小蓝单「更多 → 更新」也会跳到这里），可自定义清单地址、检查更新、查看更新说明、一键更新

## 目录速览

| 路径 | 内容 |
| --- | --- |
| `tauri/` | Tauri 外壳、Vue 功能页（`src/features/*` + `src/shared/star-*.css`）、小蓝单与桌宠窗、`tests/`（Vitest 组件测试）、`src-tauri/` Rust 主进程 |
| `tauri/public/` | 独立学习平台静态资源：`legacy-study.html`、`study/*.js`（ES 模块）、`study.css`/`theme.css`/`study-settings.css`、`study-settings.js` |
| `study_sidecar.py` / `study_sidecar.spec` / `build_sidecar.py` | Python sidecar 入口、PyInstaller 配置与构建冒烟脚本 |
| `app/` | 应用装配：`study_platform`（共享数据/学习 Hub）、`settings_hub`（设置/导出/诊断/更新） |
| `core/` | 基础设施：文件锁、DPAPI、token 校验、静态服务、事件总线、定价/用量、审批策略、诊断/导出/更新器 |
| `domain/` | 学习域：SQLite 分域存储与业务事务、各 `*_ops.py`、REST/MCP 注册表、课表解析与教务归一化 |
| `chat/` | 聊天与 Agent：聊天发送/历史、工具集与审批执行、主动陪伴节奏、记忆整理 |
| `integrations/` | 插件宿主与运行时、插件/桌宠/QQ/表情包/教务抓取 Hub |
| `tests/` | Python 与 JS 回归测试 |

## 许可

代码 MIT（见 `LICENSE`）；美术素材与第三方运行时另有条款，见 `NOTICE.md` 与 `AUTHORS.md`。个人数据（聊天、密钥、存档）只存本机 `%APPDATA%/WhalePet`，不入库、不上传。
