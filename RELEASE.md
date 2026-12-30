# 糯米 Tauri 版发布操作单

> 目标：任一发布版本都能追溯到源码版本、真实构建产物、SHA-256 和 `tauri-latest.json`。
>
> 原则：**先构建和测试，再上传产物，最后更新发布清单**；任何一步失败都停止，不生成“看似成功”的清单。

---

## 1. 发布前检查

1. 更新 `tauri/src-tauri/tauri.conf.json` 与 `tauri/package.json` 版本号，确认 `settings_hub.SettingsHub(..., version=...)` 展示版本一致。
2. 在项目根运行三件套：

```powershell
uv run --python 3.13 --with pytest python -m pytest
node --test "tests/js/**/*.test.js"
cd tauri
npm run build
```

3. 检查工作区，确保没有误带入密钥、`plugin_data/`、构建产物等文件。

---

## 2. 构建与校验

```powershell
uv run --python 3.13 --with pyinstaller==6.22.3 python build_sidecar.py --copy-to-tauri
cd tauri
npm run tauri build
```

`build_sidecar.py` 会自动冒烟自检（就绪握手、`/api/study/health`、插件清单、桌宠动作清单）并打印 sidecar SHA-256；安装包产物在 `tauri/src-tauri/target/release/bundle/nsis/`。

---

## 3. 上传 GitHub Release

GitHub Release 资产名**只支持 ASCII**：中文文件名会被接口静默剥离（例如 `糯米_0.1.0_x64-setup.exe` 变成 `_0.1.0_x64-setup.exe`），导致更新清单 URL 失效。上传前先把安装包复制成纯 ASCII 名称，例如 `whalepet_0.1.0_x64-setup.exe`。

```powershell
Copy-Item "tauri/src-tauri/target/release/bundle/nsis/糯米_0.1.0_x64-setup.exe" `
  "tauri/src-tauri/target/release/bundle/nsis/whalepet_0.1.0_x64-setup.exe"
gh release create 0.1.0 "tauri/src-tauri/target/release/bundle/nsis/whalepet_0.1.0_x64-setup.exe" `
  --repo yuyangblue/whalepet `
  --title "0.1.0" `
  --notes "本次版本更新说明"
```

上传后确认 Release tag、资产文件名与下载地址可访问，且下载文件 SHA-256 与本地安装包一致。

---

## 4. 生成并提交 tauri-latest.json

用真实安装包计算 SHA-256 与 size，禁止手工填写这两个字段：

```powershell
Get-FileHash "tauri/src-tauri/target/release/bundle/nsis/糯米_0.1.0_x64-setup.exe" -Algorithm SHA256
(Get-Item "tauri/src-tauri/target/release/bundle/nsis/糯米_0.1.0_x64-setup.exe").Length
```

仓库根 `tauri-latest.json` 示例：

```json
{
  "tauriVersion": "0.1.0",
  "version": "0.1.0",
  "url": "https://github.com/yuyangblue/whalepet/releases/download/0.1.0/whalepet_0.1.0_x64-setup.exe",
  "sha256": "<真实 SHA-256>",
  "size": <真实字节数>,
  "notes": "本次版本更新说明"
}
```

`url` 必须与实际上传的 ASCII 资产名一致；提交并推送清单后再发版。

---

## 5. 升级验证

1. 在旧版本客户端设置页「应用更新」点击检查更新。
2. 确认版本号、说明、大小正确。
3. 点击一键更新，确认下载与 SHA-256 校验通过。
4. 等待主进程退出、sidecar 回收、robocopy 覆盖并自动重启。
5. 确认 `domain.db`、聊天记录、配置和插件状态均保留。

---

## 6. 回滚

- 保留上一个可用 `tauri-latest.json` 和对应 Release 资产。
- 若新版本异常，先把 `tauri-latest.json` 恢复到上一个稳定版本，再推送。
- 不删除旧 Release 资产，保证回滚地址仍可下载。
