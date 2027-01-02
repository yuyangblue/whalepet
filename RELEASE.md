# 糯米 Tauri 版发布操作单

> 目标：任一发布版本都能追溯到源码版本、真实构建产物、SHA-256、签名清单和 `tauri-latest.json`。
>
> 原则：**先递增版本号、构建和测试，再传产物，签名清单，最后更新发布清单**；任何一步失败都停止，不生成“看似成功”的清单。

---

## 0. 版本号与密钥

- 版本号四处必须一致：`core/version.py`（`APP_VERSION`）、`tauri/package.json`、`tauri/src-tauri/tauri.conf.json`、`tauri/src-tauri/Cargo.toml`；`tests/test_tauri_version_baseline.py` 会校验。
- **每次发版都必须递增版本号**（如 `0.2.1` → `0.2.2`）。更新器按版本号比较新旧，版本号不涨会导致「检查更新」永远显示已是最新。
- 发布签名密钥（RSA-2048）：
  - 公钥内置在 `core/tauri_updater.py` 的 `UPDATE_PUBLIC_KEY_PEM`（入库）。
  - 私钥**不入库**，单独保管在仓库外，例如 `C:\Users\29469\开发\更新签名私钥\whalepet_release_private.pem`；丢失后旧版本客户端将无法验证后续清单，需要发版轮换公钥。

---

## 1. 发布前检查

1. 递增版本号（见上）。
2. 在项目根运行三件套：

```powershell
uv run --python 3.13 --with pytest python -m pytest
node --test "tests/js/**/*.test.js"
cd tauri
npm test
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

`build_sidecar.py` 会自动冒烟自检（就绪握手、`/api/study/health`、插件清单、桌宠动作清单）并打印 sidecar SHA-256；安装包产物在 `tauri/src-tauri/target/release/bundle/nsis/`（文件名随版本号变化，如 `糯米_0.2.1_x64-setup.exe`）。

---

## 3. 上传 GitHub Release

GitHub Release 资产名**只支持 ASCII**：中文文件名会被接口静默剥离（例如 `糯米_0.2.1_x64-setup.exe` 变成 `_0.2.1_x64-setup.exe`），导致更新清单 URL 失效。上传前先把安装包复制成纯 ASCII 名称，例如 `whalepet_0.2.1_x64-setup.exe`。

```powershell
Copy-Item "tauri/src-tauri/target/release/bundle/nsis/糯米_0.2.1_x64-setup.exe" `
  "tauri/src-tauri/target/release/bundle/nsis/whalepet_0.2.1_x64-setup.exe"
gh release create 0.2.1 "tauri/src-tauri/target/release/bundle/nsis/whalepet_0.2.1_x64-setup.exe" `
  --repo yuyangblue/whalepet `
  --title "0.2.1" `
  --notes "本次版本更新说明"
```

新版本用新 tag（如 `0.2.1`）新建 Release，旧版本资产保留用于回滚。上传后确认 Release tag、资产文件名与下载地址可访问，且下载文件 SHA-256 与本地安装包一致。

---

## 4. 生成并签名 tauri-latest.json

用真实安装包计算 SHA-256 与 size，并用发布私钥签名（禁止手工填写哈希）：

```powershell
python sign_release.py `
  --pkg "tauri/src-tauri/target/release/bundle/nsis/whalepet_0.2.1_x64-setup.exe" `
  --version 0.2.1 `
  --url "https://github.com/yuyangblue/whalepet/releases/download/0.2.1/whalepet_0.2.1_x64-setup.exe" `
  --notes "一句话更新说明" `
  --changelog "第一条更新点" --changelog "第二条更新点" `
  --key "C:\Users\29469\开发\更新签名私钥\whalepet_release_private.pem" `
  --out tauri-latest.json
python sign_release.py --verify tauri-latest.json
```

清单示例：

```json
{
  "tauriVersion": "0.2.1",
  "version": "0.2.1",
  "url": "https://github.com/yuyangblue/whalepet/releases/download/0.2.1/whalepet_0.2.1_x64-setup.exe",
  "sha256": "<真实 SHA-256>",
  "size": 12345678,
  "notes": "一句话更新说明",
  "changelog": ["第一条更新点", "第二条更新点"],
  "signature": "<RSA-SHA256 签名 base64>"
}
```

- `url` 必须与实际上传的 ASCII 资产名一致。
- 远程清单必须带有效签名，客户端 `core/tauri_updater.py` 验签通过才会采用；本地文件（`file:` 或盘符路径）用于离线/测试可免签。
- 已有清单只补/重签时：`python sign_release.py --manifest tauri-latest.json --key <私钥路径>`。

提交并推送清单后再发版；标签如 `0.2.1` / `v0.2.1` 指向同一提交。

---

## 5. 升级验证

1. 在旧版本客户端主窗「设置 → 应用更新」（或小蓝单「更多 → 更新」）点击检查更新。
2. 确认版本号、更新说明（changelog）、大小正确，并显示「清单签名有效」。
3. 点击一键更新，确认下载与 SHA-256 校验通过。
4. 等待主进程退出、sidecar 回收、静默安装 `/S` 完成并自动重启；可查看 `%APPDATA%\WhalePet\update\last_result.txt` 是否 `OK`。
5. 确认 `domain.db`、聊天记录、配置和插件状态均保留，主窗「设置」显示新版本号。
6. 偷换清单（改 notes/sha/url）或换一把公钥后，检查更新应报签名校验失败。

本地测试可用本地清单（免签）指向本地安装包，把 `version` 写成比当前更高的版本号即可验证完整链路。

---

## 6. 回滚

- 保留上一个可用 `tauri-latest.json`（含签名）和对应 Release 资产。
- 若新版本异常，把 `tauri-latest.json` 恢复到上一个稳定版本并重新签名推送（注意：客户端只会把更高的版本视为更新，回滚需要把回滚版本号写高或另发补丁版本）。
- 不删除旧 Release 资产，保证回滚地址仍可下载。
