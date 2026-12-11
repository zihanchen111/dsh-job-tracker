# 求职进度挂件（JobTracker）

一个常驻 Windows 桌面的求职进度挂件，同时提供 DSH 插件入口：在 DSH 里一键安装、启动和管理，关闭 DSH 后仍可独立运行。

- 不需要 Excel、不需要云账号、不需要模型 Key
- 在挂件内新增、编辑、删除投递记录
- 固定状态 + 自定义状态（六面、HR 面、Offer 审批中……）
- 投递日期与最新流程更新时间分开记录
- 满 10 天自动标记「长时等待」
- 状态配色、筛选、搜索、统计
- 官方招聘链接：手动填写 / 本地缓存 / 可选联网检索
- 可选同步：WebDAV（坚果云、Nextcloud 等）；本地共享文件夹在后续版本提供
- 可选只读展示模式，供家人或第二台电脑查看

## 安装

### 作为 DSH 插件（推荐）

要求：Windows 10 1809+ / Windows 11 x64，DSH Desktop 0.2.2-rc.3+。

1. 打开 DSH → 左侧栏 **插件**；
2. 从 **发现** 搜索「求职进度」（市场收录后），或选择本地 `plugin/` 目录 / `.tgz` 包安装；
3. 插件会安装并校验桌面运行组件，并在桌面创建「求职进度」快捷方式（优先 .lnk，失败时回退 .cmd）；双击它启动挂件。
4. 数据保存在 `%LOCALAPPDATA%\JobTracker`，不随插件升级丢失。

> 市场条目尚未发布时，只能使用本地目录/tgz 安装；发布步骤见 [docs/PUBLISH.md](docs/PUBLISH.md)。
>
> DSH 的 workspace-write 沙箱会限制插件直接拉起桌面程序；因此推荐双击桌面快捷方式启动，程序会在沙箱外写入用户数据目录。

> DSH Desktop 的 profile 由 App 管理，**不要**使用 `dsh plugin --profile desktop add`。

### 独立运行

下载 Release 中的 `JobTracker-<version>-win64.zip`，解压后双击 `JobTracker.exe`。

## 首次使用

首次启动会显示引导：

- **开始记录**：创建空白数据；
- **查看示例**：使用独立的 `demo.db`，不会计入正式统计；
- **从旧 Excel 导入**：合并历史记录。

之后在挂件顶部点「+」新增，卡片上的 ✎ 编辑。

## 数据位置

| 内容 | 路径 |
|---|---|
| 数据库 | `%LOCALAPPDATA%\JobTracker\tracker.db` |
| 日志 | `%LOCALAPPDATA%\JobTracker\logs\` |
| 备份 | `%LOCALAPPDATA%\JobTracker\backup\` |
| 运行组件 | `%LOCALAPPDATA%\JobTracker\runtime\<version>\` |
| 示例库 | `%LOCALAPPDATA%\JobTracker\demo.db` |

插件安装目录不保存用户数据；升级、禁用、卸载插件都不会删除数据。

## 从旧版本升级

如果检测到 `%LOCALAPPDATA%\InternshipTracker\tracker.db`，首次启动会**复制**到新目录并升级到 schema v3；旧目录保留不动。

## 同步（可选，默认关闭）

设置 →「同步」可选择：

- **不启用**（默认）
- 本地共享文件夹同步在后续版本提供；当前支持 WebDAV
- **WebDAV**：坚果云、Nextcloud 等

凭据使用 Windows DPAPI 加密，不会写进日志或共享快照。

## 从源码构建

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest -q
powershell -ExecutionPolicy Bypass -File build\build.ps1 -SkipTests
```

产物：`dist\JobTracker\JobTracker.exe` 与 `dist\JobTracker-3.0.0-win64.zip`。

插件：

```powershell
node --check plugin\index.js
node --check plugin\client.js
cd plugin; npm pack
```

## 支持范围与限制

- 首版仅支持 Windows 10/11 x64。
- 未签名 exe 可能触发 SmartScreen 提示。
- 展示模式只隐藏编辑入口，不是网盘权限控制。
- 招聘链接只使用公开可访问的官方 URL；发现错误欢迎提 Issue。

## 许可

MIT。详见 [LICENSE](LICENSE) 与 [PRIVACY.md](PRIVACY.md)。
