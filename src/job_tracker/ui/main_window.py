"""主窗口：无边框卡片式挂件。"""
from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QSizeGrip,
    QSystemTrayIcon,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..config import APP_NAME, SLOGAN
from ..domain import sorting, status as st
from ..domain.models import RecordView
from ..domain.record_service import RecordError
from ..domain.stats import compute as compute_stats
from ..excel.dates import parse_date_value
from ..links.service import ResolveOutcome
from . import icons, theme
from .settings_dialog import SettingsDialog
from .tray import Tray
from .widgets.filter_bar import FilterBar
from .widgets.hover_tip import attach_hover_tip
from .widgets.link_dialog import LinkDialog
from .widgets.record_card import RecordCard
from .widgets.record_editor import RecordEditorDialog
from .widgets.stat_card import StatCard

STATE_COLORS = {
    "ok": "#3FA97A",
    "busy": "#D9A441",
    "error": "#C9706B",
    "idle": "#B9BEC5",
}

log = logging.getLogger(__name__)


class TitleBar(QWidget):
    pin_toggled = Signal(bool)
    compact_toggled = Signal()
    minimize_clicked = Signal()
    close_clicked = Signal()
    add_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TitleBar")
        self.setFixedHeight(52)
        self._drag_offset: Optional[QPoint] = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 9, 8, 4)
        layout.setSpacing(6)

        text_column = QVBoxLayout()
        text_column.setContentsMargins(0, 0, 0, 0)
        text_column.setSpacing(1)
        self.title_label = QLabel(APP_NAME)
        self.title_label.setObjectName("AppTitle")
        title = self.title_label
        slogan = QLabel(SLOGAN)
        slogan.setObjectName("Slogan")
        text_column.addWidget(title)
        text_column.addWidget(slogan)
        layout.addLayout(text_column, 1)

        self.sync_label = QLabel("准备中")
        self.sync_label.setObjectName("SyncDot")
        self.sync_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(self.sync_label, 0)

        self.add_btn = QToolButton(self)
        self.add_btn.setObjectName("AddButton")
        self.add_btn.setCursor(Qt.PointingHandCursor)
        self.add_btn.setFixedSize(22, 22)
        self.add_btn.setIcon(icons.glyph_icon("+", "#FFFFFF", 15, bold=True))
        attach_hover_tip(self.add_btn, lambda: "新增一条投递")
        self.add_btn.clicked.connect(self.add_requested.emit)
        layout.addWidget(self.add_btn, 0)

        self.pin_btn = self._button("钉", "窗口置顶")
        self.pin_btn.setCheckable(True)
        self.pin_btn.setIcon(icons.pin_icon(False))
        self.pin_btn.toggled.connect(self._on_pin)

        self.compact_btn = self._button("简", "精简模式")
        self.compact_btn.clicked.connect(self.compact_toggled.emit)
        self.compact_btn.setIcon(icons.glyph_icon("▤", theme.SUBTEXT, 15))

        self.min_btn = self._button("—", "最小化到任务栏")
        self.min_btn.clicked.connect(self.minimize_clicked.emit)
        self.min_btn.setIcon(icons.glyph_icon("–", theme.SUBTEXT, 17))

        self.close_btn = self._button("×", "关闭到托盘")
        self.close_btn.clicked.connect(self.close_clicked.emit)
        self.close_btn.setIcon(icons.glyph_icon("✕", theme.SUBTEXT, 14))

        for button in (self.pin_btn, self.compact_btn, self.min_btn, self.close_btn):
            layout.addWidget(button, 0)

    def _button(self, text: str, tooltip: str) -> QToolButton:
        button = QToolButton(self)
        button.setObjectName("TitleButton")
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedSize(24, 24)
        button.setIconSize(QSize(14, 14))
        attach_hover_tip(button, lambda: tooltip)
        return button

    def _on_pin(self, checked: bool) -> None:
        self.pin_btn.setIcon(icons.pin_icon(checked))
        self.pin_toggled.emit(checked)

    def set_sync_state(self, text: str, level: str = "idle") -> None:
        self.sync_label.setText(text)
        color = STATE_COLORS.get(level, STATE_COLORS["idle"])
        self.sync_label.setStyleSheet("color:%s; font-size:11px;" % color)

    def set_manage_mode(self, enabled: bool) -> None:
        self.add_btn.setVisible(enabled)

    def set_title(self, title: str) -> None:
        self.title_label.setText(title)

    def set_pin(self, checked: bool) -> None:
        blocked = self.pin_btn.blockSignals(True)
        self.pin_btn.setChecked(checked)
        self.pin_btn.setIcon(icons.pin_icon(checked))
        self.pin_btn.blockSignals(blocked)

    # ------------------------------------------------------------ 拖动

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = (
                event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
            )
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.window().move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        self.compact_toggled.emit()
        super().mouseDoubleClickEvent(event)


class MainWindow(QWidget):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self._cards: List[RecordCard] = []
        self._empty_hint: Optional[QLabel] = None
        self._link_dialog: Optional[LinkDialog] = None
        self._link_company: str = ""
        self._compact = False
        self._normal_height = 640
        self._quitting = False
        self._tray_hint_shown = False
        self._geometry_timer = QTimer(self)
        self._geometry_timer.setSingleShot(True)
        self._geometry_timer.setInterval(500)
        self._geometry_timer.timeout.connect(self._save_geometry)

        self.setWindowTitle(APP_NAME)
        self._app_title = APP_NAME
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setMinimumSize(360, 240)
        self.resize(420, 620)
        self._build()
        self._setup_tray()
        self._connect()
        self._install_shortcuts()
        self._restore_state()
        self.refresh()

    def _install_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+R"), self, activated=lambda: self.controller.sync_now(manual=True))
        QShortcut(QKeySequence("Esc"), self, activated=self._hide_to_tray)
        QShortcut(QKeySequence("Ctrl+Q"), self, activated=self.quit_app)

    # ------------------------------------------------------------ 构建

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._root = QFrame()
        self._root.setObjectName("RootFrame")
        outer.addWidget(self._root)

        root_layout = QVBoxLayout(self._root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self._titlebar = TitleBar()
        root_layout.addWidget(self._titlebar)

        self._content = QWidget()
        content = QVBoxLayout(self._content)
        content.setContentsMargins(14, 2, 14, 8)
        content.setSpacing(9)
        root_layout.addWidget(self._content, 1)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(7)
        self._stat_cards: Dict[str, StatCard] = {
            "total": StatCard("累计投递"),
            "active": StatCard("进行中"),
            "interview": StatCard("面试阶段"),
            "offer": StatCard("Offer"),
        }
        grid.addWidget(self._stat_cards["total"], 0, 0)
        grid.addWidget(self._stat_cards["active"], 0, 1)
        grid.addWidget(self._stat_cards["interview"], 1, 0)
        grid.addWidget(self._stat_cards["offer"], 1, 1)
        content.addLayout(grid)

        self.filter_bar = FilterBar()
        content.addWidget(self.filter_bar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("background: transparent;")
        self._list_host = QWidget()
        self._list_layout = QVBoxLayout(self._list_host)
        self._list_layout.setContentsMargins(0, 0, 0, 2)
        self._list_layout.setSpacing(8)
        self._list_layout.addStretch(1)
        self.scroll.setWidget(self._list_host)
        content.addWidget(self.scroll, 1)

        self._footer_row = QWidget()
        footer = QHBoxLayout(self._footer_row)
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(4)
        self._footer_text = QLabel("尚未同步")
        self._footer_text.setObjectName("FooterText")
        footer.addWidget(self._footer_text, 1)
        self._grip = QSizeGrip(self._root)
        self._grip.setFixedSize(14, 14)
        footer.addWidget(self._grip, 0, Qt.AlignRight | Qt.AlignBottom)
        content.addWidget(self._footer_row)

    def _setup_tray(self) -> None:
        self.tray = Tray(self)
        self.tray.show()
        log.info(
            "托盘状态：可用=%s 图标可见=%s",
            QSystemTrayIcon.isSystemTrayAvailable(),
            self.tray.icon.isVisible(),
        )

    def _tray_ready(self) -> bool:
        """托盘是否真的可用：不可用时绝不能把窗口藏起来，否则程序就找不回来了。"""
        try:
            return bool(QSystemTrayIcon.isSystemTrayAvailable() and self.tray.icon.isVisible())
        except Exception:  # noqa: BLE001
            return False

    def _connect(self) -> None:
        self.controller.data_changed.connect(self.refresh)
        self.controller.sync_started.connect(self._on_sync_started)
        self.controller.sync_finished.connect(self._on_sync_finished)
        self.controller.link_changed.connect(self._on_link_changed)

        self._titlebar.pin_toggled.connect(self._set_always_on_top)
        self._titlebar.compact_toggled.connect(self._toggle_compact)
        self._titlebar.minimize_clicked.connect(self._minimize_to_taskbar)
        self._titlebar.close_clicked.connect(self._hide_to_tray)
        self._titlebar.add_requested.connect(self.add_record)

        self.filter_bar.changed.connect(self._on_filter_changed)

        self.tray.show_requested.connect(self._toggle_visibility)
        self.tray.sync_requested.connect(lambda: self.controller.sync_now(manual=True))
        self.tray.open_excel_requested.connect(self.controller.open_excel_file)
        self.tray.settings_requested.connect(self.open_settings)
        self.tray.quit_requested.connect(self.quit_app)
        self.tray.pin_toggled.connect(self._set_always_on_top)
        self.tray.compact_toggled.connect(self._toggle_compact)
        self.tray.autostart_toggled.connect(self._set_autostart)
        if hasattr(self.tray, "add_requested"):
            self.tray.add_requested.connect(self.add_record)

    def _restore_state(self) -> None:
        settings = self.controller.settings
        self._titlebar.set_pin(settings.get_bool("always_on_top", False))
        self._apply_window_flag(settings.get_bool("always_on_top", False))
        self._restore_geometry()
        state = {
            "status": settings.get("status_filter") or "全部",
            "query": "",
            "hide_ended": settings.get_bool("hide_ended", False),
            "long_wait": False,
            "sort": settings.get("sort_key") or sorting.SORT_RECENT,
        }
        self.filter_bar.set_state(state)
        self.tray.set_states(
            pin=settings.get_bool("always_on_top", False),
            compact=settings.get_bool("compact", False),
            autostart=self.controller.autostart_enabled(),
        )
        if settings.get_bool("compact", False):
            QTimer.singleShot(0, lambda: self._toggle_compact(True))

    # ------------------------------------------------------------ 渲染

    def refresh(self) -> None:
        views = self.controller.views()
        stats = compute_stats(views)
        self._stat_cards["total"].set_value(stats.total)
        self._stat_cards["active"].set_value(stats.active)
        self._stat_cards["interview"].set_value(stats.interview)
        self._stat_cards["offer"].set_value(stats.offer)
        self._footer_text.setText(self.controller.status_text())
        self.tray.set_excel_enabled(not self.controller.is_remote_mode())
        self.apply_role()
        self._rebuild_cards(views)

    def apply_title(self, title: str, demo: bool = False) -> None:
        title = (title or APP_NAME).strip() or APP_NAME
        suffix = "（示例）" if demo else ""
        self._app_title = title + suffix
        self.setWindowTitle(self._app_title)
        self._titlebar.set_title(self._app_title)
        self.tray.set_title(self._app_title)

    def apply_role(self) -> None:
        """管理/展示模式：只影响界面入口，不涉及网盘权限。"""
        editable = self.controller.can_edit()
        self._titlebar.set_manage_mode(editable)
        if hasattr(self.tray, "set_manage_mode"):
            self.tray.set_manage_mode(editable)

    def _filtered(self, views: List[RecordView]) -> List[RecordView]:
        state = self.filter_bar.state()
        return sorting.view(
            views,
            sort_key=str(state["sort"]),
            status_filter=str(state["status"]),
            query=str(state["query"]),
            hide_ended=bool(state["hide_ended"]),
            long_wait_only=bool(state["long_wait"]),
        )

    def _rebuild_cards(self, views: List[RecordView]) -> None:
        for card in self._cards:
            self._list_layout.removeWidget(card)
            card.deleteLater()
        self._cards = []

        hint = getattr(self, "_empty_hint", None)
        if hint is not None:
            self._list_layout.removeWidget(hint)
            hint.deleteLater()
            self._empty_hint = None

        shown = self._filtered(views)
        editable = self.controller.can_edit()
        if not shown:
            hint = QLabel(
                "还没有记录。\n点右上角「+」新增一条投递，或从 Excel 导入历史数据。"
                if not views else "当前筛选条件下没有记录。"
            )
            hint.setObjectName("EmptyHint")
            hint.setAlignment(Qt.AlignCenter)
            hint.setMinimumHeight(120)
            hint.setWordWrap(True)
            self._list_layout.insertWidget(0, hint)
            self._empty_hint = hint
            return

        for index, view in enumerate(shown):
            card = RecordCard(view, editable=editable)
            card.open_link.connect(self._open_url)
            card.request_link.connect(self._request_link)
            card.edit_record.connect(self.edit_record)
            card.delete_record.connect(self.delete_record)
            card.copy_company.connect(self._copy_company)
            self._list_layout.insertWidget(index, card)
            self._cards.append(card)

    # ------------------------------------------------------------ 状态

    def _on_sync_started(self, kind: str) -> None:
        self._titlebar.set_sync_state("同步中…", "busy")

    def _on_sync_finished(self, result) -> None:
        if getattr(result, "ok", False):
            self._titlebar.set_sync_state("已同步", "ok")
        else:
            self._titlebar.set_sync_state("同步异常", "error")
            self.tray.notify("同步异常", getattr(result, "message", "读取失败"))
        self.refresh()

    def _on_filter_changed(self) -> None:
        state = self.filter_bar.state()
        settings = self.controller.settings
        settings.set("status_filter", state["status"])
        settings.set("sort_key", state["sort"])
        settings.set("hide_ended", bool(state["hide_ended"]))
        self._rebuild_cards(self.controller.views())

    # ------------------------------------------------------------ 窗口行为

    def _apply_window_flag(self, on_top: bool) -> None:
        flags = self.windowFlags()
        if on_top:
            flags |= Qt.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowStaysOnTopHint
        visible = self.isVisible()
        self.setWindowFlags(flags)
        if visible:
            self.show()

    def _set_always_on_top(self, checked: bool) -> None:
        self.controller.settings.set("always_on_top", checked)
        self._titlebar.set_pin(checked)
        self.tray.set_states(
            pin=checked,
            compact=self._compact,
            autostart=self.controller.autostart_enabled(),
        )
        self._apply_window_flag(checked)

    def _toggle_compact(self, checked: Optional[bool] = None) -> None:
        target = (not self._compact) if checked is None else bool(checked)
        if target == self._compact:
            return
        self._compact = target
        for widget in (self.filter_bar, self.scroll, self._footer_row):
            widget.setVisible(not target)
        if target:
            self._normal_height = max(self.height(), 300)
            self.setMinimumHeight(160)
            self.resize(self.width(), 214)
            self.tray.set_states(
                pin=self.controller.settings.get_bool("always_on_top", False),
                compact=True,
                autostart=self.controller.autostart_enabled(),
            )
        else:
            self.setMinimumHeight(360)
            self.resize(self.width(), max(self._normal_height, 420))
            self.tray.set_states(
                pin=self.controller.settings.get_bool("always_on_top", False),
                compact=False,
                autostart=self.controller.autostart_enabled(),
            )
        self.controller.settings.set("compact", target)
        self._rebuild_cards(self.controller.views())

    def _set_autostart(self, enabled: bool) -> None:
        self.controller.set_autostart(enabled)

    def _minimize_to_taskbar(self) -> None:
        """最小化＝收进任务栏，随时点回来；不用托盘也能找得到。"""
        log.info("最小化到任务栏")
        if self.isHidden():
            self.show()
        self.showMinimized()

    def _hide_to_tray(self) -> None:
        if not self._tray_ready():
            log.warning("托盘不可用，改为最小化到任务栏")
            self._minimize_to_taskbar()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                QMessageBox.information(
                    self,
                    "托盘不可用",
                    "当前系统没有可用的通知区域（托盘），已把窗口最小化到任务栏。\n"
                    "你仍然可以用任务栏图标把它还原。",
                )
            return
        log.info("隐藏到托盘")
        self.hide()
        self.tray.set_visible_state(False)
        self.tray.notify(
            APP_NAME,
            "已隐藏到托盘（右下角通知区域，可能收在 ^ 里）。双击图标即可恢复，"
            "再次运行程序也能唤回窗口。",
        )

    def _toggle_visibility(self) -> None:
        if self.isVisible():
            self.hide()
            self.tray.set_visible_state(False)
        else:
            self.show()
            self.raise_()
            self.activateWindow()
            self.tray.set_visible_state(True)

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, "tray"):
            self.tray.set_visible_state(True)

    def closeEvent(self, event):
        if self._quitting:
            event.accept()
            return
        if not self._tray_ready():
            # 没有托盘就绝不能悄悄消失
            event.ignore()
            self._minimize_to_taskbar()
            return
        event.ignore()
        self._hide_to_tray()

    def quit_app(self) -> None:
        log.info("用户退出程序")
        self._quitting = True
        self._save_geometry()
        self.controller.shutdown()
        self.tray.hide()
        QApplication.quit()

    # ------------------------------------------------------------ 几何

    def moveEvent(self, event):
        super().moveEvent(event)
        if not self._compact:
            self._geometry_timer.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self._compact:
            self._geometry_timer.start()

    def _save_geometry(self) -> None:
        if self._compact:
            return
        rect = self.geometry()
        self.controller.settings.set(
            "window_geometry", "%d,%d,%d,%d" % (rect.x(), rect.y(), rect.width(), rect.height())
        )

    def _restore_geometry(self) -> None:
        raw = self.controller.settings.get("window_geometry") or ""
        screens = QGuiApplication.screens()
        try:
            x, y, width, height = [int(part) for part in str(raw).split(",")]
        except (ValueError, TypeError):
            self._center_on_screen()
            return
        if width < 340 or height < 220:
            self._center_on_screen()
            return
        rect = QRect(x, y, width, height)
        for screen in screens:
            if screen.availableGeometry().intersects(rect):
                self.setGeometry(rect)
                return
        self._center_on_screen()

    def _center_on_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        available = screen.availableGeometry()
        width, height = 420, min(640, available.height() - 80)
        self.setGeometry(
            available.center().x() - width // 2,
            available.center().y() - height // 2,
            width,
            height,
        )

    # ------------------------------------------------------------ 动作

    def _open_url(self, url: str) -> None:
        self.controller.open_url(url)

    def _copy_company(self, company: str) -> None:
        QApplication.clipboard().setText(company)
        self.tray.notify(APP_NAME, "已复制公司名称：%s" % company)

    def add_record(self) -> None:
        if not self.controller.can_edit():
            return
        dialog = RecordEditorDialog(self.controller, None, self)
        if dialog.exec() != QDialog.Accepted or dialog.action != "save":
            return
        try:
            self.controller.create_record(dialog.payload)
            self.tray.notify(APP_NAME, "已新增：%s / %s" % (
                dialog.payload.company, dialog.payload.position))
        except RecordError as exc:
            QMessageBox.warning(self, "保存失败", exc.message)
        self.refresh()

    def edit_record(self, uid: str) -> None:
        if not self.controller.can_edit():
            return
        application = self.controller.record_for_edit(uid)
        if application is None:
            QMessageBox.warning(self, "记录不存在", "这条记录可能已经被删除。")
            return
        dialog = RecordEditorDialog(self.controller, application, self)
        if dialog.exec() != QDialog.Accepted:
            return
        if dialog.action == "delete":
            self.controller.delete_record(uid)
            self.refresh()
            return
        try:
            result = self.controller.update_record(uid, dialog.payload)
            self.tray.notify(APP_NAME, result.message)
        except RecordError as exc:
            QMessageBox.warning(self, "保存失败", exc.message)
        self.refresh()

    def delete_record(self, uid: str) -> None:
        if not self.controller.can_edit():
            return
        application = self.controller.record_for_edit(uid)
        if application is None:
            return
        confirm = QMessageBox.question(
            self,
            "删除记录",
            "确定删除「%s / %s」吗？\n删除后无法从挂件恢复（会保留一份数据库备份）。" %
            (application.company, application.position),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if confirm != QMessageBox.Yes:
            return
        try:
            self.controller.delete_record(uid)
        except RecordError as exc:
            QMessageBox.warning(self, "删除失败", exc.message)
        self.refresh()

    def _request_link(self, company: str) -> None:
        if self._link_dialog is not None:
            self._link_dialog.close()
        dialog = LinkDialog(company, self)
        dialog.open_url = self.controller.open_url
        dialog.retry_requested = lambda: self.controller.resolve_link(company, force=True)
        dialog.manual_requested = lambda: self._manual_link(company, dialog)
        dialog.chosen = lambda url: self._choose_candidate(company, url, dialog)
        dialog.show_loading()
        self._link_dialog = dialog
        self._link_company = company

        outcome = self.controller.link_for(company)
        if outcome and outcome.status in ("verified", "pending_confirm", "none"):
            self._apply_link_outcome(company, outcome)
        self.controller.resolve_link(company, force=False)
        dialog.show()

    def _apply_link_outcome(self, company: str, outcome: ResolveOutcome) -> None:
        if outcome.status == "verified":
            self._link_dialog.show_verified(outcome.url, outcome.page_type)
        elif outcome.status == "pending_confirm":
            self._link_dialog.show_pending(outcome.message, outcome.candidates)
        else:
            self._link_dialog.show_failure(outcome.message)

    def _on_link_changed(self, company: str, outcome: ResolveOutcome) -> None:
        if self._link_dialog is not None and company == self._link_company:
            self._apply_link_outcome(company, outcome)
        self.refresh()

    def _choose_candidate(self, company: str, url: str, dialog: LinkDialog) -> None:
        self.controller.choose_candidate(company, url)
        dialog.accept()
        self.refresh()

    def _ask_text(self, title: str, label: str, default: str = "") -> tuple:
        """带中文按钮的输入框，避免对话框出现英文 OK/Cancel。"""
        dialog = QInputDialog(self)
        dialog.setWindowTitle(title)
        dialog.setLabelText(label)
        dialog.setInputMode(QInputDialog.TextInput)
        dialog.setTextValue(default)
        dialog.setOkButtonText("确定")
        dialog.setCancelButtonText("取消")
        dialog.resize(420, dialog.sizeHint().height())
        accepted = dialog.exec() == QDialog.Accepted
        return dialog.textValue(), accepted

    def _manual_link(self, company: str, dialog: LinkDialog) -> None:
        text, ok = self._ask_text(
            "手动填写招聘链接",
            "粘贴企业官方招聘页面地址：\n",
            "",
        )
        if not ok or not text.strip():
            return
        url = text.strip()
        if not url.startswith(("http://", "https://")):
            QMessageBox.warning(dialog, "地址格式不对", "链接需要以 http:// 或 https:// 开头。")
            return
        self.controller.set_manual_link(company, url)
        dialog.accept()
        self.refresh()

    def _edit_date(self, uid: str, field: str) -> None:
        view = next((item for item in self.controller.views() if item.uid == uid), None)
        if view is None:
            return
        current = view.status_start_date if field == "status_start_date" else view.applied_date
        title = "补录状态更新日期" if field == "status_start_date" else "补录投递日期"
        hint = "当前：%s\n格式 2026.12.03，留空则清除补录\n\n日期：" % (
            current.strftime("%Y-%m-%d") if current else "未设置"
        )
        text, ok = self._ask_text(
            title, hint, current.strftime("%Y-%m-%d") if current else ""
        )
        if not ok:
            return
        raw = text.strip()
        if not raw:
            self.controller.set_override(uid, field, None)
            self.refresh()
            return
        parsed, invalid = parse_date_value(raw)
        if parsed is None:
            QMessageBox.warning(self, "日期无法识别", "请填写形如 2026-12-03 的日期。")
            return
        self.controller.set_override(uid, field, parsed.isoformat())
        self.refresh()

    def open_settings(self) -> None:
        dialog = SettingsDialog(self.controller, self)
        if dialog.exec() == QDialog.Accepted:
            self._titlebar.set_pin(self.controller.settings.get_bool("always_on_top", False))
            self._apply_window_flag(self.controller.settings.get_bool("always_on_top", False))
            self.tray.set_states(
                pin=self.controller.settings.get_bool("always_on_top", False),
                compact=self._compact,
                autostart=self.controller.autostart_enabled(),
            )
            self.refresh()
