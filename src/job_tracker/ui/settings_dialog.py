"""设置面板：数据源、共享发布/订阅、刷新节奏、窗口行为、链接匹配、模型开关。"""
from __future__ import annotations

from pathlib import Path
from typing import Dict

from PySide6.QtCore import QTime, Qt

from ..security import SecretError, protect, unprotect
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from .. import config, startup
from ..config import REFRESH_INTERVAL_RANGE
from ..share.webdav import WebDavClient, WebDavConfig, WebDavError


class SettingsDialog(QDialog):
    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle("设置")
        self.setMinimumWidth(470)
        self.resize(500, 660)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(4, 4, 6, 4)
        root.setSpacing(10)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        # ---- 数据来源
        mode_group = QGroupBox("数据来源")
        mode_layout = QVBoxLayout(mode_group)
        self.local_radio = QRadioButton("本地 Excel（我这台电脑自己维护）")
        self.remote_radio = QRadioButton("共享订阅（每天定时从网盘拉取，只读）")
        self.local_radio.toggled.connect(self._toggle_mode)
        mode_layout.addWidget(self.local_radio)
        mode_layout.addWidget(self.remote_radio)
        mode_hint = QLabel("父母电脑选「共享订阅」；自己的电脑保持「本地 Excel」并打开下方「共享发布」。")
        mode_hint.setObjectName("DialogHint")
        mode_hint.setWordWrap(True)
        mode_layout.addWidget(mode_hint)
        root.addWidget(mode_group)

        # ---- 使用模式
        role_group = QGroupBox("使用模式")
        role_layout = QVBoxLayout(role_group)
        self.manage_radio = QRadioButton("管理模式：可以新增、编辑、删除（我这台电脑）")
        self.view_radio = QRadioButton("展示模式：只读，无编辑入口（父母电脑）")
        role_layout.addWidget(self.manage_radio)
        role_layout.addWidget(self.view_radio)
        role_hint = QLabel("展示模式只是隐藏编辑入口，不等于网盘权限；共享订阅会自动按展示模式运行。")
        role_hint.setObjectName("DialogHint")
        role_hint.setWordWrap(True)
        role_layout.addWidget(role_hint)
        root.addWidget(role_group)

        # ---- 本地数据源
        self.local_group = QGroupBox("本地数据源")
        form = QFormLayout(self.local_group)
        form.setLabelAlignment(Qt.AlignRight)
        form.setSpacing(8)

        path_row = QWidget()
        path_layout = QHBoxLayout(path_row)
        path_layout.setContentsMargins(0, 0, 0, 0)
        path_layout.setSpacing(6)
        self.excel_edit = QLineEdit()
        self.excel_edit.setReadOnly(True)
        browse = QPushButton("浏览…")
        browse.setObjectName("Ghost")
        browse.clicked.connect(self._browse)
        path_layout.addWidget(self.excel_edit, 1)
        path_layout.addWidget(browse, 0)
        form.addRow("Excel 文件", path_row)

        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(*REFRESH_INTERVAL_RANGE)
        self.interval_spin.setSingleStep(60)
        self.interval_spin.setSuffix(" 秒")
        form.addRow("定时检查间隔", self.interval_spin)

        self.hour_spin = QSpinBox()
        self.hour_spin.setRange(0, 23)
        self.hour_spin.setSuffix(" 点")
        form.addRow("每日完整同步", self.hour_spin)

        data_dir = QLabel(str(config.app_data_dir()))
        data_dir.setObjectName("DialogHint")
        data_dir.setWordWrap(True)
        data_dir.setToolTip("数据库、日志与备份都保存在这里")
        form.addRow("数据目录", data_dir)

        transfer_row = QHBoxLayout()
        import_btn = QPushButton("从 Excel 导入")
        import_btn.setObjectName("Ghost")
        import_btn.clicked.connect(self._import_excel)
        export_btn = QPushButton("导出 Excel 备份")
        export_btn.setObjectName("Ghost")
        export_btn.clicked.connect(self._export_excel)
        transfer_row.addWidget(import_btn)
        transfer_row.addWidget(export_btn)
        transfer_row.addStretch(1)
        form.addRow("迁移/备份", transfer_row)

        legacy_hint = QLabel("V2 起以本机数据库为准，Excel 只用于导入与备份，不再自动监听。")
        legacy_hint.setObjectName("DialogHint")
        legacy_hint.setWordWrap(True)
        form.addRow("", legacy_hint)
        root.addWidget(self.local_group)

        # ---- 共享发布
        self.publish_group = QGroupBox("共享发布（把我的进度发到网盘，给父母端看）")
        publish_layout = QVBoxLayout(self.publish_group)
        publish_layout.setSpacing(6)
        self.publish_check = QCheckBox("启用发布：每次同步后自动上传副本")
        self.publish_check.toggled.connect(self._toggle_publish)
        publish_layout.addWidget(self.publish_check)

        self.publish_form = QWidget()
        publish_form = QFormLayout(self.publish_form)
        publish_form.setContentsMargins(0, 0, 0, 0)
        publish_form.setLabelAlignment(Qt.AlignRight)
        publish_form.setSpacing(6)

        self.publish_dir_edit = QLineEdit()
        self.publish_dir_edit.setPlaceholderText("https://dav.example.com/dav/JobTracker/")
        self.publish_user_edit = QLineEdit()
        self.publish_user_edit.setPlaceholderText("坚果云登录邮箱")
        self.publish_pass_edit = QLineEdit()
        self.publish_pass_edit.setEchoMode(QLineEdit.Password)
        self.publish_pass_edit.setPlaceholderText("第三方应用密码（不是登录密码）")
        self.strip_notes_check = QCheckBox("发布时省略「备注」列（仅影响 Excel 镜像）")
        self.legacy_check = QCheckBox("同时发布 Excel 镜像（旧版父母端兼容，建议保留）")

        publish_form.addRow("网盘目录", self.publish_dir_edit)
        publish_form.addRow("账号", self.publish_user_edit)
        publish_form.addRow("应用密码", self.publish_pass_edit)
        publish_form.addRow("", self.legacy_check)
        publish_form.addRow("", self.strip_notes_check)

        publish_buttons = QHBoxLayout()
        publish_test = QPushButton("测试连接")
        publish_test.setObjectName("Ghost")
        publish_test.clicked.connect(lambda: self._test_connection("publish"))
        publish_buttons.addWidget(publish_test)
        publish_buttons.addStretch(1)
        publish_form.addRow("", publish_buttons)
        publish_layout.addWidget(self.publish_form)
        root.addWidget(self.publish_group)

        # ---- 共享订阅
        self.remote_group = QGroupBox("共享订阅（父母端使用）")
        remote_layout = QVBoxLayout(self.remote_group)
        remote_form = QFormLayout()
        remote_form.setContentsMargins(0, 0, 0, 0)
        remote_form.setLabelAlignment(Qt.AlignRight)
        remote_form.setSpacing(6)

        self.remote_dir_edit = QLineEdit()
        self.remote_dir_edit.setPlaceholderText("与发布端相同的目录地址")
        self.remote_user_edit = QLineEdit()
        self.remote_user_edit.setPlaceholderText("坚果云登录邮箱")
        self.remote_pass_edit = QLineEdit()
        self.remote_pass_edit.setEchoMode(QLineEdit.Password)
        self.remote_pass_edit.setPlaceholderText("建议为父母端单独生成一个应用密码")

        self.remote_time_edit = QTimeEdit()
        self.remote_time_edit.setDisplayFormat("HH:mm")
        self.remote_time_edit.setTime(QTime(19, 0))

        self.fetch_on_start_check = QCheckBox("启动时如果今天还没更新过，就补拉一次")

        remote_form.addRow("网盘目录", self.remote_dir_edit)
        remote_form.addRow("账号", self.remote_user_edit)
        remote_form.addRow("应用密码", self.remote_pass_edit)
        remote_form.addRow("每天更新时间", self.remote_time_edit)
        remote_form.addRow("", self.fetch_on_start_check)

        remote_buttons = QHBoxLayout()
        remote_test = QPushButton("测试连接")
        remote_test.setObjectName("Ghost")
        remote_test.clicked.connect(lambda: self._test_connection("remote"))
        remote_buttons.addWidget(remote_test)
        remote_buttons.addStretch(1)
        remote_form.addRow("", remote_buttons)

        remote_layout.addLayout(remote_form)
        remote_hint = QLabel("共享订阅模式下本机不读取 Excel，只按时间从网盘拉取。")
        remote_hint.setObjectName("DialogHint")
        remote_hint.setWordWrap(True)
        remote_layout.addWidget(remote_hint)
        root.addWidget(self.remote_group)

        # ---- 窗口行为
        behavior = QGroupBox("窗口与启动")
        behavior_layout = QVBoxLayout(behavior)
        behavior_layout.setSpacing(6)
        self.top_check = QCheckBox("窗口置顶")
        self.compact_check = QCheckBox("精简模式（只显示概览）")
        self.autostart_check = QCheckBox("开机自动启动")
        behavior_layout.addWidget(self.top_check)
        behavior_layout.addWidget(self.compact_check)
        behavior_layout.addWidget(self.autostart_check)
        root.addWidget(behavior)

        # ---- 链接匹配
        links = QGroupBox("官方招聘链接")
        links_layout = QVBoxLayout(links)
        links_layout.setSpacing(6)
        self.autofill_check = QCheckBox("允许联网自动匹配（只发送公司名称）")
        self.autofill_check.toggled.connect(self._toggle_autofill)
        links_layout.addWidget(self.autofill_check)

        self.stale_spin = QSpinBox()
        self.stale_spin.setRange(1, 365)
        self.stale_spin.setSuffix(" 天")
        stale_row = QHBoxLayout()
        stale_row.addWidget(QLabel("缓存复检周期"))
        stale_row.addWidget(self.stale_spin)
        stale_row.addStretch(1)
        links_layout.addLayout(stale_row)

        self.cache_list = QListWidget()
        self.cache_list.setMinimumHeight(80)
        links_layout.addWidget(self.cache_list)

        cache_buttons = QHBoxLayout()
        remove_btn = QPushButton("删除选中缓存")
        remove_btn.setObjectName("Ghost")
        remove_btn.clicked.connect(self._remove_cache)
        refresh_btn = QPushButton("复检全部")
        refresh_btn.setObjectName("Ghost")
        refresh_btn.clicked.connect(self._refresh_cache)
        cache_buttons.addWidget(remove_btn)
        cache_buttons.addWidget(refresh_btn)
        cache_buttons.addStretch(1)
        links_layout.addLayout(cache_buttons)
        root.addWidget(links)

        # ---- 模型
        llm = QGroupBox("大模型（可选，默认关闭）")
        llm_layout = QVBoxLayout(llm)
        llm_layout.setSpacing(6)
        self.llm_check = QCheckBox("启用大模型辅助判断（仅在官网歧义时使用）")
        llm_layout.addWidget(self.llm_check)

        self.base_edit = QLineEdit()
        self.base_edit.setPlaceholderText("例如 https://api.deepseek.com/v1")
        self.model_edit = QLineEdit()
        self.model_edit.setPlaceholderText("例如 deepseek-chat")
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.Password)
        self.key_edit.setPlaceholderText("仅保存在本机；也可用环境变量 IT_LLM_API_KEY")

        llm_form = QFormLayout()
        llm_form.setLabelAlignment(Qt.AlignRight)
        llm_form.setSpacing(6)
        llm_form.addRow("接口地址", self.base_edit)
        llm_form.addRow("模型名称", self.model_edit)
        llm_form.addRow("API Key", self.key_edit)
        llm_layout.addLayout(llm_form)
        root.addWidget(llm)

        # ---- 按钮
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setObjectName("Ghost")
        cancel.clicked.connect(self.reject)
        save = QPushButton("保存并应用")
        save.setObjectName("Primary")
        save.clicked.connect(self._save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        outer.addLayout(buttons)

        self._load()

    # ------------------------------------------------------------ 数据

    @staticmethod
    def _read_secret(settings, key: str) -> str:
        raw = str(settings.get(key) or "")
        if not raw:
            return ""
        try:
            return unprotect(raw)
        except SecretError:
            return ""

    @staticmethod
    def _protect(text: str) -> str:
        text = (text or "").strip()
        return protect(text) if text else ""

    def _load(self) -> None:
        settings = self.controller.settings
        remote = str(settings.get("source_mode") or "local") == "remote"
        self.remote_radio.setChecked(remote)
        self.local_radio.setChecked(not remote)

        self.excel_edit.setText(str(settings.get("excel_path") or ""))
        self.interval_spin.setValue(settings.get_int("refresh_interval_s", 1800))
        self.hour_spin.setValue(settings.get_int("full_sync_hour", 9))

        self.publish_check.setChecked(settings.get_bool("publish_enabled", False))
        self.publish_dir_edit.setText(str(settings.get("publish_dir") or ""))
        self.publish_user_edit.setText(str(settings.get("publish_user") or ""))
        self.publish_pass_edit.setText(self._read_secret(settings, "publish_password"))
        self.strip_notes_check.setChecked(settings.get_bool("publish_strip_notes", False))
        self.legacy_check.setChecked(settings.get_bool("publish_legacy_xlsx", True))
        is_view = str(settings.get("app_role") or "manage") == "view"
        self.view_radio.setChecked(is_view)
        self.manage_radio.setChecked(not is_view)

        self.remote_dir_edit.setText(str(settings.get("remote_dir") or ""))
        self.remote_user_edit.setText(str(settings.get("remote_user") or ""))
        self.remote_pass_edit.setText(self._read_secret(settings, "remote_password"))
        target = str(settings.get("remote_time") or "19:00")
        try:
            hour, minute = [int(part) for part in target.split(":")]
            self.remote_time_edit.setTime(QTime(hour, minute))
        except ValueError:
            self.remote_time_edit.setTime(QTime(19, 0))
        self.fetch_on_start_check.setChecked(settings.get_bool("remote_fetch_on_start", True))

        self.top_check.setChecked(settings.get_bool("always_on_top", False))
        self.compact_check.setChecked(settings.get_bool("compact", False))
        self.autostart_check.setChecked(startup.is_enabled())
        self.autofill_check.setChecked(settings.get_bool("link_autofill", True))
        self.stale_spin.setValue(settings.get_int("link_stale_days", 30))
        self.llm_check.setChecked(settings.get_bool("llm_enabled", False))
        self.base_edit.setText(str(settings.get("llm_base_url") or ""))
        self.model_edit.setText(str(settings.get("llm_model") or ""))
        self.key_edit.setText(self._read_secret(settings, "llm_api_key"))
        self._toggle_autofill(self.autofill_check.isChecked())
        self._toggle_publish(self.publish_check.isChecked())
        self._toggle_mode()
        self._load_cache()

    def _toggle_mode(self) -> None:
        remote = self.remote_radio.isChecked()
        self.local_group.setVisible(not remote)
        self.publish_group.setVisible(not remote)
        self.remote_group.setVisible(remote)

    def _toggle_publish(self, enabled: bool) -> None:
        self.publish_form.setEnabled(enabled)

    def _load_cache(self) -> None:
        self.cache_list.clear()
        for entry in self.controller.cached_links():
            url = str(entry.get("url") or "")
            status = str(entry.get("status") or "")
            suffix = " 待确认" if status == "pending_confirm" else ""
            item = QListWidgetItem("%s%s\n%s" % (entry.get("company") or "", suffix, url))
            item.setData(Qt.UserRole, entry.get("company_norm") or "")
            self.cache_list.addItem(item)

    def _toggle_autofill(self, enabled: bool) -> None:
        self.stale_spin.setEnabled(enabled)
        self.cache_list.setEnabled(enabled)

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择投递记录 Excel", str(self.excel_edit.text() or Path.home()),
            "Excel 文件 (*.xlsx *.xlsm)",
        )
        if path:
            self.excel_edit.setText(path)

    def _selected_norm(self) -> str:
        item = self.cache_list.currentItem()
        return str(item.data(Qt.UserRole) or "") if item else ""

    def _remove_cache(self) -> None:
        norm = self._selected_norm()
        if not norm:
            return
        self.controller.forget_link(norm)
        self._load_cache()

    def _refresh_cache(self) -> None:
        self.controller.refresh_link_cache()
        self._load_cache()

    # ------------------------------------------------------------ 导入导出

    def _import_excel(self) -> None:
        result = self.controller.import_excel()
        if result.ok:
            QMessageBox.information(
                self, "导入完成",
                "已合并 %d 条记录（新增 %d、更新 %d）。" %
                (result.rows_total, result.added, result.updated),
            )
        else:
            QMessageBox.warning(self, "导入失败", result.message)
        self._load_cache()

    def _export_excel(self) -> None:
        default = str(Path.home() / "Desktop" / "投递记录备份.xlsx")
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 Excel 备份", default, "Excel 文件 (*.xlsx)"
        )
        if not path:
            return
        try:
            target = self.controller.export_excel(Path(path))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "导出失败", str(exc))
            return
        QMessageBox.information(self, "导出完成", "已导出到：\n%s" % target)

    # ------------------------------------------------------------ 连接测试

    def _test_connection(self, mode: str) -> None:
        if mode == "publish":
            directory = self.publish_dir_edit.text().strip()
            user = self.publish_user_edit.text().strip()
            password = self.publish_pass_edit.text().strip()
        else:
            directory = self.remote_dir_edit.text().strip()
            user = self.remote_user_edit.text().strip()
            password = self.remote_pass_edit.text().strip()

        if not (directory and user and password):
            QMessageBox.warning(self, "信息不完整", "请先填写网盘目录、账号和应用密码。")
            return

        QApplication.setOverrideCursor(QCursor(Qt.WaitCursor))
        try:
            client = WebDavClient(WebDavConfig(directory=directory, username=user, password=password))
            message = client.check()
        except WebDavError as exc:
            QMessageBox.warning(self, "连接失败", exc.message)
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "连接失败", str(exc))
            return
        finally:
            QApplication.restoreOverrideCursor()
        QMessageBox.information(self, "连接成功", message)

    # ------------------------------------------------------------ 保存

    def _save(self) -> None:
        remote = self.remote_radio.isChecked()
        if not remote:
            excel = self.excel_edit.text().strip()
            if excel and not Path(excel).exists():
                QMessageBox.warning(self, "路径无效", "选择的 Excel 文件不存在，请重新选择。")
                return
            if self.publish_check.isChecked():
                if not (
                    self.publish_dir_edit.text().strip()
                    and self.publish_user_edit.text().strip()
                    and self.publish_pass_edit.text().strip()
                ):
                    QMessageBox.warning(self, "发布信息不完整", "开启发布需要填写目录、账号和应用密码。")
                    return
        else:
            if not (
                self.remote_dir_edit.text().strip()
                and self.remote_user_edit.text().strip()
                and self.remote_pass_edit.text().strip()
            ):
                QMessageBox.warning(self, "订阅信息不完整", "请填写目录、账号和应用密码。")
                return

        try:
            publish_password = self._protect(self.publish_pass_edit.text())
            remote_password = self._protect(self.remote_pass_edit.text())
            llm_api_key = self._protect(self.key_edit.text())
        except SecretError as exc:
            QMessageBox.warning(self, "凭据保存失败", str(exc))
            return

        values: Dict[str, object] = {
            "source_mode": "remote" if remote else "local",
            "app_role": "view" if self.view_radio.isChecked() else "manage",
            "excel_path": self.excel_edit.text().strip(),
            "refresh_interval_s": self.interval_spin.value(),
            "full_sync_hour": self.hour_spin.value(),
            "publish_enabled": self.publish_check.isChecked() and not remote,
            "publish_dir": self.publish_dir_edit.text().strip(),
            "publish_user": self.publish_user_edit.text().strip(),
            "publish_password": publish_password,
            "publish_strip_notes": self.strip_notes_check.isChecked(),
            "publish_legacy_xlsx": self.legacy_check.isChecked(),
            "remote_dir": self.remote_dir_edit.text().strip(),
            "remote_user": self.remote_user_edit.text().strip(),
            "remote_password": remote_password,
            "remote_time": self.remote_time_edit.time().toString("HH:mm"),
            "remote_fetch_on_start": self.fetch_on_start_check.isChecked(),
            "always_on_top": self.top_check.isChecked(),
            "compact": self.compact_check.isChecked(),
            "link_autofill": self.autofill_check.isChecked(),
            "link_stale_days": self.stale_spin.value(),
            "llm_enabled": self.llm_check.isChecked() and bool(self.base_edit.text().strip()),
            "llm_base_url": self.base_edit.text().strip(),
            "llm_model": self.model_edit.text().strip(),
            "llm_api_key": llm_api_key,
        }
        self.controller.apply_settings(values)
        if self.autostart_check.isChecked() != startup.is_enabled():
            startup.set_enabled(self.autostart_check.isChecked())
            self.controller.settings.set("autostart", self.autostart_check.isChecked())
        self.accept()
