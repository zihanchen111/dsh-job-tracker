"""圆角状态药丸标签。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from .. import theme


class StatusPill(QLabel):
    def __init__(self, text: str = "", bg: str = "#F3F4F6", fg: str = theme.SUBTEXT, parent=None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(self.sizePolicy().horizontalPolicy().Fixed if False else self.sizePolicy())
        self.configure(text, bg, fg)

    def configure(self, text: str, bg: str, fg: str) -> None:
        self.setText(text)
        self.setStyleSheet(theme.pill_style(bg, fg))
        self.adjustSize()
