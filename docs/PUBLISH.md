# 发布到 DSH 插件市场

本文件是发布操作清单。当前插件版本 `0.2.0`，运行组件 `3.0.0`。

## 0. 前置条件

| 条件 | 说明 |
|---|---|
| GitHub 仓库 public | 市场安装后，插件要从 Release 下载运行组件；私有仓库的资产匿名 404 |
| npm 账号 | 插件本身通过 npm 分发；需要 `dsh-job-tracker` 包名 |
| Catalog 收录 | 市场索引来自 `dsh-plugin-catalog`，需要向 awesome-dsh-plugin 提交条目 |

> 只在本地/家庭使用可以跳过 npm 与 Catalog，直接用本地目录或 tgz 安装。

## 1. 切换仓库为 public

GitHub → Settings → General → Danger Zone → Change visibility → Public。

切换后验证（不要带 token）：

```powershell
curl.exe -sS -o NUL -w "%{http_code}`n" https://github.com/zihanchen111/dsh-job-tracker
curl.exe -sS -o NUL -w "%{http_code}`n" https://github.com/zihanchen111/dsh-job-tracker/releases/download/v3.0.0/JobTracker-3.0.0-win64.zip
```

两条都应返回 `200`。第二条返回 404 时，插件首装下载会失败。

## 2. 发布 npm 包

```powershell
cd plugin
npm login
npm pack --dry-run        # 确认文件清单，不应包含 test/、node_modules、大文件
npm publish --access public
```

发布后验证：

```powershell
npm view dsh-job-tracker version
```

包内容应包含：

- `index.js`、`client.js`、`lib/`
- `locale/`、`icon.svg`、`docs/DETAIL.md`
- `cordis.patch.yml`、`runtime-manifest.json`
- `README.md`、`LICENSE`

## 3. 提交 Catalog

1. Fork https://github.com/awesome-dsh-plugin/awesome-dsh-plugin
2. 在 README 的 **Workflow & Automation**（或 **Tools & Capabilities**）分类下加入：

```markdown
- [zihanchen111/dsh-job-tracker](https://github.com/zihanchen111/dsh-job-tracker) - 桌面求职进度挂件与 DSH 插件：本地记录、状态时间线、可选 WebDAV 同步与只读展示。
```

3. 提交 PR，说明安装方式与验证步骤。

合并后索引会更新：

```text
https://cdn.jsdelivr.net/npm/dsh-plugin-catalog/index.json
```

DSH → 插件 → 发现 → 添加索引源，粘贴上面的 URL，即可搜索 `dsh-job-tracker`。

## 4. 发布后验证

在干净环境（无本地 link、无 Python）：

1. 设置 → 插件 → 发现 → 搜索「求职进度」；
2. 安装 `dsh-job-tracker`；
3. 首次启动能下载 Release 运行组件并校验 SHA-256；
4. 挂件出现，新增记录可用；
5. 关闭 DSH 后挂件存活，重开不重复启动；
6. 卸载插件不删除 `%LOCALAPPDATA%\JobTracker`。

## 5. 版本更新流程

1. 修改 `src/job_tracker/config.py` 的 `VERSION` 与 `build/version_info.txt`；
2. 重新构建并打包：

   ```powershell
   powershell -ExecutionPolicy Bypass -File build\build.ps1 -SkipTests
   ```

3. 更新 `plugin/runtime-manifest.json` 的 `latest`、URL、SHA-256、size；
4. 创建 GitHub Release `v<app_version>`，上传 zip 与 `checksums.json`；
5. 修改 `plugin/package.json` 的 `version`，`npm publish`；
6. 更新 CHANGELOG 与 Catalog 条目（如需要）。

## 6. 回退

- 插件：`npm unpublish dsh-job-tracker@<version>` 或 `npm deprecate`；用户可安装旧版本。
- 运行组件：`plugin/runtime-manifest.json` 可固定旧版本；Release 保留历史资产。
- 数据：`%LOCALAPPDATA%\JobTracker` 与插件版本无关，升级/回退不迁移。

## 7. 当前状态

- [x] 运行组件构建、校验、Release 资产（私有仓库）
- [x] 插件代码、配置页、图标、locale、详情文档
- [ ] 仓库 public
- [ ] npm 发布
- [ ] Catalog PR
- [ ] 干净环境安装验证
