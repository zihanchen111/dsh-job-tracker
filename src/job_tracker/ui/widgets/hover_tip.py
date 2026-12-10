"""自绘悬停提示。

不用 QToolTip：Windows 下它的底色会被系统主题接管，深色模式下会出现
黑底黑字。这里用普通的无边框窗口 + 显式样式，颜色完全可控。
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QEvent, QObject, QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from .. import theme

CARD_QSS = """
#HoverTipCard {
    background: #FFFFFF;
    border: 1px solid #E3E6EB;
    border-radius: 8px;
}
#HoverTipText {
    color: #1F2329;
    background: transparent;
    font-size: 11px;
}
"""


class HoverTip(QWidget):
    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.ToolTip | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setStyleSheet(CARD_QSS)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._card = QFrame(self)
        self._card.setObjectName("HoverTipCard")
        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(10, 8, 10, 8)
        self._label = QLabel()
        self._label.setObjectName("HoverTipText")
        self._label.setTextFormat(Qt.PlainText)
        self._label.setWordWrap(False)
        card_layout.addWidget(self._label)
        layout.addWidget(self._card)

    def show_text(self, text: str, anchor: QWidget) -> None:
        if not text:
            return
        self._label.setText(text)
        self._label.adjustSize()
        card_w = self._label.width() + 20
        card_h = self._label.height() + 16
        self.resize(card_w, card_h)
        self._card.setGeometry(0, 0, card_w, card_h)

        anchor_pos = anchor.mapToGlobal(QPoint(-8, anchor.height() + 6))
        screen = QGuiApplication.screenAt(anchor_pos) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry() if screen else None
        x, y = anchor_pos.x(), anchor_pos.y()
        if area is not None:
            x = min(max(x, area.left() + 4), area.right() - card_w - 4)
            if y + card_h > area.bottom():
                y = anchor.mapToGlobal(QPoint(0, -card_h - 4)).y()
        self.move(x, y)
        self.show()
        self.raise_()


class _HoverFilter(QObject):
    def __init__(self, widget: QWidget, provider: Callable[[], str]):
        super().__init__(widget)
        self.widget = widget
        self.provider = provider
        self.tip: Optional[HoverTip] = None

    def eventFilter(self, obj, event):
        etype = event.type()
        if etype == QEvent.Enter:
            if self.tip is None:
                self.tip = HoverTip()
            self.tip.show_text(self.provider(), self.widget)
        elif etype in (QEvent.Leave, QEvent.MouseButtonPress, QEvent.Hide, QEvent.Wheel):
            if self.tip is not None:
                self.tip.hide()
        elif etype == QEvent.ToolTip:
            # 吞掉系统 tooltip
            return True
        return False


def attach_hover_tip(widget: QWidget, provider: Callable[[], str]) -> None:
    """给控件挂一个自绘提示；provider 每次悬停时取最新文案。"""
    widget._hover_filter = _HoverFilter(widget, provider)  # type: ignore[attr-defined]
    widget.installEventFilter(widget._hover_filter)  # type: ignore[attr-defined]
    widget.setToolTip("")  # 清掉系统 tooltip，避免重复
