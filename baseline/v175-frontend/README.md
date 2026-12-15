# v175-frontend 阶段基线

这是 v170 第一阶段通过验收时的前端与打包快照，用来在后续改 Python Agent、
再做前端样式或重新打包时做逐文件对照。

## 固定了什么

| 目录/文件 | 内容 |
|---|---|
| `frontend/src/` | Vue 3 + TypeScript 源码（挂载、消息流、计划卡、类型、桥接） |
| `frontend/package.json` | 构建脚本和依赖声明 |
| `frontend/package-lock.json` | 依赖锁文件；重装用 `npm ci` |
| `frontend/tsconfig.json` / `vite.config.ts` | TypeScript、Vite 与 `process.env` 替换配置 |
| `webui/chat-view.js` | 已构建的离线消息流产物 |
| `host/index.html` / `app.js` / `style.css` / `pure.js` | 宿主页面入口和缓存号对应版本 |
| `whalepet.spec` | PyInstaller 打包清单（含 `webui` 和 `action_center`） |
| `manifest.json` | 以上文件的 SHA-256、大小、构建环境、发布 ZIP 哈希 |

`frontend/node_modules/` 不纳入基线，恢复时用 `package-lock.json` 执行
`npm ci` 即可。基线只读，不要在这里直接改文件；需要新基线时另建
`v171-...` 目录。

## 对照当前工作区

```powershell
cd C:\Users\29469\WorkBuddy\2026-11-10-20-42-24\pet
python baseline\v175-frontend\verify.py
```

全部一致时返回 0，并打印 `PASS: 18/18`；有差异时逐项打印 `DIFF` 和原因，
返回 1。脚本同时检查基线副本本身，防止基线被误改。

## 从基线重建

```powershell
cd frontend
npm ci
npm run typecheck
npm run build
cd ..
# 确认 webui/chat-view.js 与基线一致后，再改 index.html 的缓存号并打包
python build_release.py --out C:\Users\29469\Doubao\chats\2026-12-09\new-chat-2
```

如果只改宿主 `app.js` / `style.css` / `index.html`，仍需同步提升对应的
`?b=` 缓存号；`manifest.json` 的 `build.host_cache` 记录了本次通过的版本。

## 本次基线对应

- 应用版本：`v170`
- 发布 ZIP：`鲸鱼娘便携版_v170.zip`，19,913,583 bytes
- SHA-256：`81cecec88d8f11761873060e6c1a2bcc799825939de753ba54334fa7b64f38ed`
- 前端构建：Node `v22.23.2`、npm `10.9.8`、`npm run build`
- 已通过：420/547/560/760/1024 布局、Vue 挂载、旧聊天历史、草稿/滚动、计划卡确认、
  v169 审批卡回归、包内资源一致性和 ZIP CRC。

