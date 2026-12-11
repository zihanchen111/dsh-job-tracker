# 求职进度挂件

在 DSH 中安装本插件后，可以获得一个独立的桌面求职进度挂件。

## 功能

- 在挂件里新增、编辑、删除投递记录，不需要 Excel。
- 固定状态 + 自定义状态（六面、HR 面、Offer 审批中等）。
- 投递日期、最新流程更新时间、长时等待标签。
- 状态配色、进度统计、筛选与搜索。
- 官方招聘链接缓存、可选联网检索。
- 可选同步：WebDAV；可选只读展示模式。

## 使用

1. 安装插件后，请在插件面板点「创建桌面快捷方式」，双击桌面「求职进度」启动挂件（沙箱下不保证自动启动）。
2. 首次启动会下载并校验桌面运行组件；离线环境请在插件配置里填写 `runtimePath`。
3. 数据保存在 `%LOCALAPPDATA%\JobTracker`，插件升级、禁用或卸载都不会删除它。
4. 关闭 DSH 后挂件继续运行；再次打开 DSH 不会重复启动实例。
5. 桌面快捷方式优先创建 .lnk（带程序图标），PowerShell 不可用时回退 .cmd。

## 配置

在 DSH 左侧栏 **插件 → 已安装 → 求职进度** 的详情页可以直接编辑下列配置。

| 字段 | 默认 | 说明 |
|---|---|---|
| `runtimePath` | 空 | 已解压的 `JobTracker.exe` 路径；为空时自动下载 |
| `dataDir` | 空 | 数据目录；为空时使用 `%LOCALAPPDATA%\JobTracker` |
| `autoStart` | `false` | DSH 启动时尝试自动启动（沙箱下可能失败） |
| `createShortcut` | `true` | 在桌面创建「求职进度」快捷方式 |
| `stopWithDsh` | `false` | DSH 退出时停止由插件启动的挂件 |
| `autoDownload` | `true` | 缺少运行组件时自动下载 |
| `runtimeVersion` | 空 | 固定运行组件版本 |
| `downloadMirror` | 空 | 下载镜像地址（https） |

## 数据与隐私

- 基础功能完全离线，不需要账号、模型 Key 或网盘。
- 同步与 AI 增强默认关闭，开启后由桌面程序自行处理凭据（Windows DPAPI 加密）。
- 本插件只负责安装、启动、停止和状态查询，不读取求职记录内容。

## 支持范围

- Windows 10 1809+ / Windows 11 x64。
- DSH Desktop 0.2.2-rc.3 及以上（`engines.dsh` 约束）。

## 许可

MIT。详见仓库根目录的 `LICENSE` 与 `PRIVACY.md`。
