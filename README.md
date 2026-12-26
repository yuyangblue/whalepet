# 鲸鱼娘（WhalePet）

Windows 桌面宠物 + 学习助手：Live2D 鲸鱼娘住在桌面上，能聊天、记待办、排今晚计划、陪专注、管课表打卡错题，数据全部存在本机 SQLite。

## 功能一览

- **桌宠本体**：Live2D 模型、透明窗口、点击穿透、托盘、拖动、紧凑/展开双形态
- **聊天**：双窗口（主窗聊天页 + 独立聊天窗），Vue 消息流，流式输出、停止重发、消息编辑（分支保留）、计划卡、附件读取
- **学习域**：待办/提醒、今晚计划、专注番茄钟与回顾、课表、打卡、倒数日、错题本、周复盘、长期记忆
- **Agent 工具**：统一 Python 工具路由 + 动作审批中心（写操作先确认再落库），无 Key 也能本地记事
- **教务导入**：武大教务/智慧珞珈课表导入（登录态只在本机浏览器内转交）
- **联网**：SearXNG 搜索（Bing/DuckDuckGo 兜底）、网页正文读取
- **数据安全**：SQLite 分域事务 + 版本守卫；data.json 仅作界面缓存，缺失/损坏自动从库恢复

## 技术栈

pywebview（WebView2）· Vue 3 + Vite + TypeScript · SQLite（分域存储 + 聊天原文库）· PyInstaller 便携打包

## 从源码构建

```powershell
# Python 3.13+，依赖按锁定版本安装
python -m pip install -r requirements.txt

# 前端（Node 22+）
cd frontend
npm ci
npm run typecheck   # vue-tsc，须 0 错误
npm run build       # 产出 ../webui/chat-view.js/.css
cd ..

# 便携包（约 3 分钟，产物在 dist/）
python build_release.py --out <输出目录>
```

源码直接运行：`python main.py`（调试环境变量见 eval 探针）。

## 测试

```powershell
# 开发与测试依赖（已在运行依赖基础上加入 pytest）
python -m pip install -r requirements-dev.txt

# Python：项目根执行；pytest.ini 已限定 tests 并排除第三方 Crypto 自测
python -m pytest

# JavaScript
node --test "tests/js/**/*.test.js"

# TypeScript
cd frontend
npm ci
npm run typecheck
cd ..
```

## 更新机制

- 版本清单：仓库根 [`latest.json`](latest.json)（`version` / `url` / `sha256` / `size` / `notes`），客户端经 raw.githubusercontent.com 与 jsDelivr 双路读取
- 更新包：挂在本仓库 [Releases](https://github.com/yuyangblue/whalepet/releases)，下载后校验 SHA-256，再由「等旧进程退出 → robocopy 覆盖 → 重启」脚本完成自更新
- 发布步骤：见 [`RELEASE.md`](RELEASE.md)
- 历史版本 v124–v126 已自旧仓 `whalepet-releases` 迁移归档至此

## 目录速览

| 路径 | 内容 |
| --- | --- |
| `main.py` | pywebview 宿主、桥接 API、Agent 循环 |
| `domain_store.py` / `domain_service.py` | SQLite 分域存储与业务事务 |
| `chat_store.py` / `action_center.py` / `agent_tool_router.py` | 聊天原文库、动作审批、工具路由 |
| `updater.py` / `static_server.py` / `whu_bridge.py` / `jwgl_import.py` | 更新器、本地服务、教务桥 |
| `app.js` / `pure.js` / `index.html` / `style.css` | 宿主页面与纯函数层 |
| `frontend/` → `webui/` | Vue 源码与构建产物 |
| `tools/` | 离线冒烟检查 |
| `baseline/` | 历史回归基线（纯源码） |

## 许可

代码 MIT（见 `LICENSE`）；美术素材与第三方运行时另有条款，见 `NOTICE.md` 与 `AUTHORS.md`。个人数据（聊天、密钥、存档）只存本机 `%APPDATA%/WhalePet` 或便携目录 `data/`，不入库、不上传。
