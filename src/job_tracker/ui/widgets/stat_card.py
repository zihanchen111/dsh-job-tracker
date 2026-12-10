"""概览统计卡片。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout


class StatCard(QFrame):
    def __init__(self, title: str, value: int = 0, parent=None):
        super().__init__(parent)
        self.setObjectName("StatCard")
        self.setMinimumHeight(58)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(0)

        self._value = QLabel(str(value))
        self._value.setObjectName("StatValue")
        self._title = QLabel(title)
        self._title.setObjectName("StatName")

        layout.addWidget(self._value)
        layout.addWidget(self._title)
        layout.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

    def set_value(self, value: int) -> None:
        self._value.setText(str(value))

    def set_title(self, title: str) -> None:
        self._title.setText(title)
