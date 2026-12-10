# 第三方组件与许可声明

JobTracker 自身代码以 MIT 许可证发布（见 [LICENSE](LICENSE)）。发布包中还包含以下第三方组件，它们分别适用各自的许可证。

## Python 运行库

| 组件 | 版本 | 许可证 | 项目主页 |
|---|---|---|---|
| PySide6 / shiboken6 | 6.5.3 | LGPL-3.0（Qt for Python） | https://www.qt.io/qt-for-python |
| Qt 6 | 6.5.x | LGPL-3.0 / 商业许可（本项目按 LGPL 使用） | https://www.qt.io/ |
| requests | 2.31.0 | Apache-2.0 | https://requests.readthedocs.io/ |
| watchdog | 3.0.0 | Apache-2.0 | https://github.com/gorakhargosh/watchdog |
| openpyxl | 3.1.2 | MIT | https://openpyxl.readthedocs.io/ |
| certifi | 2026.11.20 | MPL-2.0 | https://certifi.io/ |
| urllib3 | 2.2.3 | MIT | https://urllib3.readthedocs.io/ |
| idna | 3.15 | BSD-3-Clause | https://github.com/kjd/idna |
| charset-normalizer | 3.5.3 | MIT | https://github.com/jawah/charset_normalizer |
| et-xmlfile | 2.0.0 | MIT | https://foss.heptapod.net/openpyxl/et_xmlfile |
| PyInstaller | 6.11.1 | GPL-2.0-or-later，含 bootloader 例外 | https://pyinstaller.org/ |

## Qt / PySide6（LGPL-3.0）说明

- 发布包中的 Qt/PySide6 库未做修改。
- Qt/PySide6 以动态链接方式随程序分发；`JobTracker` 目录中的 DLL 可直接替换，满足 LGPL 对“可替换库”的要求。
- PySide6 源码：https://code.qt.io/cgit/pyside/pyside-setup.git/
- Qt 源码：https://download.qt.io/official_releases/qt/
- LGPL-3.0 全文见 [licenses/LGPL-3.0.txt](licenses/LGPL-3.0.txt)。
- 如需重新链接或替换 Qt 库，可直接替换发布目录中的 `Qt6*.dll`、`pyside6*.pyd` 等同名文件，无需修改 JobTracker 代码。

## 其他许可证全文

- Apache-2.0：[licenses/Apache-2.0.txt](licenses/Apache-2.0.txt)
- MPL-2.0：[licenses/MPL-2.0.txt](licenses/MPL-2.0.txt)
- MIT（本项目）：[LICENSE](LICENSE)

## 图标与模板

- 应用图标由项目脚本绘制，无第三方素材。
- Excel 模板由项目脚本生成，示例数据为虚构。
- 招聘链接数据集（后续版本）只收录公开可访问的官方 URL 与事实字段，不复制第三方文案。

## 说明

本文件是工程性合规说明，不构成法律意见。若你计划再分发或商用，请根据实际打包内容核对各组件许可证。
