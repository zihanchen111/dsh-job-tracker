"""系统托盘：常驻入口。"""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from ..config import APP_NAME
from . import icons, theme


class Tray(QObject):
    show_requested = Signal()
    sync_requested = Signal()
    add_requested = Signal()
    open_excel_requested = Signal()
    settings_requested = Signal()
    quit_requested = Signal()
    pin_toggled = Signal(bool)
    compact_toggled = Signal(bool)
    autostart_toggled = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.icon = QSystemTrayIcon(icons.tray_icon(), parent)
        self.icon.setToolTip(APP_NAME)
        # 用自绘菜单而不是 setContextMenu：后者在 Windows 上可能走系统深色菜单
        self.menu = self._build_menu()
        self.icon.activated.connect(self._on_activated)

    def _build_menu(self) -> QMenu:
        menu = theme.styled_menu()
        menu.addAction("显示 / 隐藏挂件", self.show_requested.emit)
        menu.addAction("立即同步", self.sync_requested.emit)
        self.act_add = menu.addAction("新增投递…", self.add_requested.emit)
        self.act_open_excel = menu.addAction("打开 Excel", self.open_excel_requested.emit)
        menu.addSeparator()

        self.act_pin = menu.addAction("窗口置顶")
        self.act_pin.setCheckable(True)
        self.act_pin.toggled.connect(self.pin_toggled.emit)

        self.act_compact = menu.addAction("精简模式")
        self.act_compact.setCheckable(True)
        self.act_compact.toggled.connect(self.compact_toggled.emit)

        self.act_autostart = menu.addAction("开机自动启动")
        self.act_autostart.setCheckable(True)
        self.act_autostart.toggled.connect(self.autostart_toggled.emit)

        menu.addSeparator()
        menu.addAction("设置…", self.settings_requested.emit)
        menu.addAction("退出", self.quit_requested.emit)
        return menu

    def _on_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_requested.emit()
        elif reason == QSystemTrayIcon.Context:
            self.menu.popup(QCursor.pos())

    def show(self) -> None:
        self.icon.show()

    def hide(self) -> None:
        self.icon.hide()

    def notify(self, title: str, message: str) -> None:
        if self.icon.isVisible() and QSystemTrayIcon.supportsMessages():
            self.icon.showMessage(title, message, icons.tray_icon(), 3000)

    def set_states(self, pin: bool = False, compact: bool = False, autostart: bool = False) -> None:
        for action, value in (
            (self.act_pin, pin),
            (self.act_compact, compact),
            (self.act_autostart, autostart),
        ):
            blocked = action.blockSignals(True)
            action.setChecked(value)
            action.blockSignals(blocked)

    def set_excel_enabled(self, enabled: bool) -> None:
        if hasattr(self, "act_open_excel"):
            self.act_open_excel.setEnabled(enabled)
            self.act_open_excel.setText("打开 Excel" if enabled else "打开 Excel（共享模式不可用）")

    def set_manage_mode(self, enabled: bool) -> None:
        if hasattr(self, "act_add"):
            self.act_add.setVisible(enabled)

    def set_title(self, title: str) -> None:
        try:
            self.icon.setToolTip(title)
        except Exception:  # noqa: BLE001
            pass

    def set_visible_state(self, visible: bool) -> None:
        text = "隐藏挂件" if visible else "显示挂件"
        for action in self.menu.actions():
            if action.text() in ("显示 / 隐藏挂件", "显示挂件", "隐藏挂件"):
                action.setText(text)
                break
