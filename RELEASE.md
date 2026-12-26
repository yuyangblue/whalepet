# 鲸鱼娘 / pet 发布操作单

> 目标：任一发布版本都能追溯到源码版本、真实构建产物、SHA-256 和 `latest.json`。
>
> 原则：**先构建和测试，再上传产物，最后更新发布清单**；任何一步失败都停止，不生成“看似成功”的清单。

---

## 1. 发布前检查

1. 修改 `main.py` 的 `APP_VERSION`（唯一版本源），例如 `v281`。
2. 更新 `C:\Users\29469\开发\实现清单3.md` 中对应完成项。
3. 在项目根运行三件套：

```powershell
python -m pytest
node --test "tests/js/**/*.test.js"
cd frontend
npm ci
npm run typecheck
cd ..
```

4. 检查工作区，确保没有误带入密钥、`plugin_data/`、构建产物等文件。

---

## 2. 构建与校验

```powershell
python build_release.py --notes "本次版本更新说明" --released 2026-12-26 --out <交付目录>
```

构建脚本会校验：

- `dist/鲸鱼娘/version.json` 与 `APP_VERSION` 一致
- zip 内 `鲸鱼娘/version.json` 与 `APP_VERSION` 一致
- `dist/鲸鱼娘/鲸鱼娘.exe` 存在
- zip 存在，并打印真实 size / SHA-256
- `latest.json` 结构合法

如果提供 `--notes`，会在 `dist/latest.json` 生成发布清单草稿；**此时不要直接提交到仓库**，因为 GitHub Release 和下载地址尚未创建。

---

## 3. 上传 GitHub Release

```powershell
gh release create v281 "dist/鲸鱼娘便携版_v281.zip" `
  --repo yuyangblue/whalepet `
  --title "v281" `
  --notes "本次版本更新说明"
```

上传后必须确认：

- Release tag 与 `APP_VERSION` 完全一致
- 资产文件名与本地 zip 名称完全一致
- 下载地址可访问

---

## 4. 生成并提交 latest.json

优先直接使用 `build_release.py` 生成的 `dist/latest.json`；若需要重新生成，使用真实 zip：

```powershell
python tools/make_latest.py --zip "dist/鲸鱼娘便携版_v281.zip" `
  --notes "本次版本更新说明" --released 2026-12-26
```

脚本会根据真实 zip 自动计算 URL、size、SHA-256。禁止手工填写这三个字段。

确认 `latest.json`：

- `version` 与 `APP_VERSION` 一致
- `url` 指向已上传的 Release 资产
- `sha256` 与本地 zip 一致
- `size` 与本地 zip 一致
- `released` 是真实日期

提交 `latest.json` 后推送仓库。

---

## 5. 升级验证

1. 在旧版本客户端点击检查更新。
2. 确认能检测到新版本，且版本号、说明、大小正确。
3. 下载并校验 SHA-256。
4. 完成覆盖升级，重启应用。
5. 确认 `app_info` 版本正确，`domain.db`、聊天记录、配置和插件状态均保留。

---

## 6. 回滚

- 保留上一个可用 `latest.json` 和对应 Release 资产。
- 若新版本异常，先把 `latest.json` 恢复到上一个稳定版本，再推送。
- 不删除旧 Release 资产，保证回滚地址仍可下载。
