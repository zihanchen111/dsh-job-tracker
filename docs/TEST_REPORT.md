# V3.0 测试报告（公开版）

- 日期：2026-12-11
- 环境：Windows 11（10.0.26100）x64 · Python 3.8.5 · PySide6 6.5.3 · PyInstaller 6.11.1 · Node.js 24
- 产物：`dist\JobTracker-3.0.0-win64.zip`（43,782,915 字节，SHA-256 `a0a741fc1cf5059532b4550710ba7b315aaaf5f66cce833d699f23d93419f941`）

## 1. 自动化测试

```
pytest -q
185 passed
```

覆盖：状态/类别、日期、等待、统计、记录增删改、Excel 导入、v1→v3 迁移、快照、WebDAV、UI、凭据加密与日志脱敏、demo 单实例隔离。

插件（Node，逐个测试文件运行）：

```
node plugin/test/manifest.test.js   # 5 passed
node plugin/test/paths.test.js      # 4 passed
node plugin/test/http.test.js       # 5 passed
node plugin/test/config.test.js     # 5 passed
19 passed
```

覆盖：版本选择、固定版本、未知版本、SHA-256、清单校验、数据目录解析、状态路径、Origin 精确校验。

## 2. 构建与打包

| 项目 | 结果 |
|---|---|
| 源码重命名 `job_tracker` | 185 测试通过 |
| PyInstaller onedir | `dist\JobTracker\`（102.8 MB） |
| exe 启动（`--data-dir` 临时目录） | 正常，schema v3，空库 0 条 |
| 首次启动心跳 | `runtime-status.json` 写入成功 |
| 旧明文凭据迁移 | 打包版启动后 `remote_password` / `llm_api_key` 变为 `dpapi:` 密文，解密回原值 |
| demo 模式 | `--demo` 使用独立 `demo.db`，7 条虚构记录，不创建 `tracker.db` |
| ZIP 解压 | 216 个条目（214 文件 + 2 目录），`JobTracker.exe` 位于根目录 |
| ZIP 路径穿越防护 | 拒绝 `..` / 绝对路径 / 盘符 |
| 运行组件清单 | SHA-256 与 size 一致 |
| 第三方许可 | zip 内含 `LICENSE`、`THIRD_PARTY_NOTICES.md`、`licenses/`（LGPL/Apache/MPL） |

## 3. 生命周期（无 DSH）

| 场景 | 结果 |
|---|---|
| `spawn(detached)` 启动 | 成功，进程存活 |
| 心跳状态查询 | 6 秒后 `running=true` |
| 关闭 DSH 后存活 | 未在本机 DSH 中实测；独立进程已由 detached 验证 |
| 重复启动 | 单实例服务按数据目录哈希命名；主程序与 demo 使用不同命名，DSH 沙箱禁止命名管道，无法在本轮验证 |
| 优雅停止 `--quit` | 受同一沙箱限制无法验证；代码路径已加 `QCoreApplication` 与连接读取保护 |
| demo 引导 | 代码路径已隔离；完整“主程序运行时点查看示例”需在无沙箱环境复测 |

## 4. 未完成 / 未实测（不虚构）

- DSH Client 面板目视确认：Host 路由已验证返回 200；面板需重启 DSH 后在界面确认。
- 运行组件匿名下载：GitHub 仓库当前为 private，Release 资产无法匿名下载；仓库改为 public 后才能验证首装下载。
- 关闭 DSH 的实机存活：需重启 DSH 并观察挂件进程。
- `--quit` 优雅停止、单实例：受 DSH 沙箱命名管道限制，需在普通桌面会话复测。
- 干净 Windows 10 VM、SmartScreen、跨设备同步：需要额外环境。
- npm 发布、Catalog 收录：需要账号与发布确认。

## 5. 隐私与合规检查

- 测试与文档中的真实企业名、个人路径、账号已替换为虚构值；`tools/gen_mock_data.py` 使用虚构公司。
- 未跟踪的 `tests/fixtures/mock_120.xlsx` 已删除。
- Git 历史将在公开前重写为单一 noreply 提交，移除历史中的个人邮箱。
- `backup/`、个人数据库、真实 Excel、截图未进入新仓库。
- 发布 zip 仅包含程序、模板、许可证；不含数据库、日志、运行状态。
- WebDAV/LLM 凭据使用 DPAPI 加密；日志通过 `RedactingFormatter` 遮蔽密码、Bearer Token 与 URL 用户信息。

## 6. 结论

桌面程序、DPAPI 迁移、demo 隔离、打包与许可声明已通过本机验证；插件 Host 路由、Origin 校验与运行组件校验通过脚本验证。剩余门禁是 DSH 面板目视确认、公开后的匿名下载验证，以及干净环境安装。
