# 发布前检查清单

## 代码与测试

- [ ] `pytest -q` 全绿
- [ ] `node --check plugin/index.js`、`client.js` 通过
- [ ] 桌面程序在干净目录启动，schema 版本为 3
- [ ] 首次引导三条路径可用（开始 / 示例 / 导入）
- [ ] 示例数据与正式数据隔离
- [ ] 旧目录 `InternshipTracker` 自动迁移
- [ ] 插件安装 / 禁用 / 重载 / 升级 / 卸载
- [ ] 关闭 DSH 后挂件存活
- [ ] 再次打开 DSH 不重复启动
- [ ] `--quit` 能优雅退出
- [ ] 运行组件下载失败、校验失败、磁盘不足有清晰提示
- [ ] zip 解压防路径穿越

## 隐私

- [ ] 仓库中无真实公司、岗位、姓名、路径、账号、密码
- [ ] `backup/`、`dist/*/data`、个人数据库未提交
- [ ] 截图为虚构示例数据
- [ ] 日志与共享快照不含凭据
- [ ] `gitleaks` / `trufflehog` 零命中

## 产物

- [ ] `dist\JobTracker-3.0.0-win64.zip`
- [ ] `dist\checksums.json` 与 `plugin/runtime-manifest.json` 的 SHA-256、size 一致
- [ ] `npm pack` 文件清单不含大文件与用户数据
- [ ] 版本号、CHANGELOG、Git tag 一致

## 发布

- [ ] 仓库可见性为 public（Release 资产需匿名可下载）
- [ ] GitHub Release 上传 zip 与 checksums
- [ ] npm 发布 `dsh-job-tracker`
- [ ] Catalog 条目（如需）
- [ ] 发布后再次从干净环境安装验证
- [ ] 回退方案已确认（旧版本插件 + 固定 runtimeVersion）
