"""首次使用引导：开始记录 / 查看示例 / 导入旧数据。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from . import theme


class OnboardingDialog(QDialog):
    """返回值 action: blank / demo / import / skip"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.action = "skip"
        self.setWindowTitle("欢迎使用求职进度")
        self.setMinimumWidth(430)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 16)
        root.setSpacing(12)

        title = QLabel("把每一次投递，都放在一个地方")
        title.setObjectName("OnboardingTitle")
        root.addWidget(title)

        intro = QLabel(
            "数据只保存在这台电脑，不需要 Excel、网盘账号或模型 Key。\n"
            "你可以先看看示例，也可以直接开始记录。"
        )
        intro.setObjectName("DialogHint")
        intro.setWordWrap(True)
        root.addWidget(intro)

        buttons = QVBoxLayout()
        buttons.setSpacing(8)

        start = QPushButton("开始记录（推荐）")
        start.setObjectName("Primary")
        start.clicked.connect(lambda: self._choose("blank"))

        demo = QPushButton("查看示例")
        demo.setObjectName("Ghost")
        demo.clicked.connect(lambda: self._choose("demo"))

        import_btn = QPushButton("从旧 Excel 导入")
        import_btn.setObjectName("Ghost")
        import_btn.clicked.connect(lambda: self._choose("import"))

        for button in (start, demo, import_btn):
            button.setCursor(Qt.PointingHandCursor)
            buttons.addWidget(button)
        root.addLayout(buttons)

        footer = QHBoxLayout()
        hint = QLabel("之后可通过 --onboarding 重新打开引导")
        hint.setObjectName("DialogHint")
        footer.addWidget(hint)
        footer.addStretch(1)
        skip = QPushButton("稍后再说")
        skip.setObjectName("Ghost")
        skip.clicked.connect(lambda: self._choose("skip"))
        footer.addWidget(skip)
        root.addLayout(footer)

    def _choose(self, action: str) -> None:
        self.action = action
        self.accept()
