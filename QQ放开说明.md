# QQ 插件「放开」说明（Tauri / sidecar）

糯米通过 **OneBot v11 HTTP** 对接外部协议端（LLBot / NapCat 等）。插件本身不登录 QQ，只做消息桥：
外部协议端把 QQ 消息 POST 到糯米的**上报口**，糯米把收到的消息转给页面/助手，回复则调协议端 HTTP 接口发送。

## 一、结构
- 外部协议端 HTTP API（默认 `http://127.0.0.1:3000`，带 `Authorization: Bearer <token>`）。
- 糯米上报口（`port`，默认 `8720`；被占用会在 8720–8739 内顺延，实际端口写回配置）。
- 收消息：协议端 POST `post_type=message` → 插件 `handler` → `ctx.to_pet(...)` → `event_bus` → 前端轮询展示。
- 回消息：`plugin_host.reply('qq', to, text)` / 模型工具 → 调协议端 `send_private_msg`/`send_group_msg`。

## 二、配置（plugins.json 的 cfg.qq）
| 键 | 含义 | 说明 |
|---|---|---|
| `api` | 协议端 HTTP 地址 | 如 `http://127.0.0.1:3000` |
| `token` | 协议端访问 token | 对应 `Authorization: Bearer` |
| `port` | 糯米上报口 | 默认 8720，占用自动顺延 |
| `readOnly` | 只读模式 | `true` 时不接回话、不暴露发送工具（默认 true） |
| `autoReply` | 允许自动回复 | 且需 `readOnly=false` 才生效 |
| `allow` | 白名单 | QQ 号/群号，逗号分隔；空=不限 |

协议端「事件上报地址」需指向糯米的 `http://127.0.0.1:<port>/`（作为 HTTP POST 上报，不要配反向 WS）。

## 三、热加载（无需重启 sidecar）
插件页开关插件后，`PluginsHub` 会写 `plugins.json` 并即时调用 `plugin_host.load/unload`：
- 开 = `host.load(pid)`（执行 setup、起上报口）；关 = `host.unload(pid)`（shutdown 上报口）。
- `readOnly`/`autoReply`/`api`/`token` 等配置项每次调用动态读取，改完即时生效；仅改 **上报口端口** 需关闭再开启一次以重绑端口。

## 四、运行时互斥（避免新旧应用双跑）
同一 QQ 只能有一个「拥有者」在收上报/登录，否则会抢上报口或双登录。
- 环境变量 `WHALEPET_RUNTIME_OWNER`：Tauri sidecar 仅当取值为 `tauri`/`sidecar`/`whale`/空 时才接管 `qq`。
- 想临时让 sidecar **让位旧应用**：设 `WHALEPET_RUNTIME_OWNER=legacy` 启动 sidecar，则 `plugins_runtime` 的 `load_gate` 会拒绝加载 `qq`（不起上报口、不登录）。
- 建议：同一时间只运行一个应用；迁移期用该变量明确归属。

## 五、离线自检（无需真实 QQ）
`tests/test_qq_bridge_stub.py` 用本地 stub OneBot：
1. 起一个假协议端，记录发出的 `send_private_msg`；
2. 向 QQ 上报口 POST 一条 `post_type=message`；
3. 断言 `event_bus` 收到 `src=qq` 事件、`ctx.reply(...)` 能经假协议端发出。
运行：`uv run --python 3.12 --with-requirements requirements-dev.txt python -m pytest tests/test_qq_bridge_stub.py -q`。

## 六、真机联调步骤
1. 启动 LLBot/NapCat 并登录，确认其 HTTP API（如 `:3000`）可访问、token 已知；
2. 在糯米插件页开启 QQ，填入 `api`/`token`，按需设 `readOnly=false`、`autoReply=true`；
3. 把协议端事件上报地址配到糯米上报口 `http://127.0.0.1:<port>/`；
4. 发一条私聊/群消息，前端应弹出收到的事件；在允许回复时回复能回到 QQ。

## 七、常见问题
- 收不到消息：多为协议端「上报方式」误配成反向 WS，或上报地址/端口不一致；确认 `port` 与上报地址一致。
- 能收不能回：`readOnly=true` 或 `autoReply=false`；或协议端 API 地址/token 不对（看插件状态里的报错）。
- 端口顺延：8720 被其它程序占用，糯米会用顺延端口，需同步更新协议端上报地址。
