"""招聘链接面板：匹配中 / 多候选待确认 / 手动填写 / 浏览器兜底。"""
from __future__ import annotations

from typing import Dict, List, Optional
from urllib.parse import quote

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)


class LinkDialog(QDialog):
    """非模态：匹配是异步的，面板只负责展示进度与提供动作。"""

    def __init__(self, company: str, parent=None):
        super().__init__(parent)
        self.company = company
        self.setWindowTitle("招聘链接")
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setMinimumWidth(360)
        self._chosen_url = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(9)

        title = QLabel(company)
        title.setObjectName("DialogTitle")
        root.addWidget(title)

        self._status = QLabel("正在查找官方招聘页面…")
        self._status.setObjectName("DialogHint")
        self._status.setWordWrap(True)
        root.addWidget(self._status)

        self._list = QListWidget()
        self._list.setVisible(False)
        self._list.setMaximumHeight(150)
        self._list.itemDoubleClicked.connect(lambda _item: self._accept_selection())
        root.addWidget(self._list)

        self._hint = QLabel("提示：优先使用企业官网的校园招聘页面，其次才是招聘主页。")
        self._hint.setObjectName("DialogHint")
        self._hint.setWordWrap(True)
        root.addWidget(self._hint)

        self.setModal(True)
        self.setWindowModality(Qt.WindowModal)
        self.setMinimumWidth(430)

        primary_row = QHBoxLayout()
        primary_row.setSpacing(7)

        self._open_btn = QPushButton("打开官网")
        self._open_btn.setObjectName("Primary")
        self._open_btn.setMinimumWidth(96)
        self._open_btn.clicked.connect(self._open_current)
        self._open_btn.setVisible(False)
        primary_row.addWidget(self._open_btn)

        self._choose_btn = QPushButton("使用所选")
        self._choose_btn.setObjectName("Primary")
        self._choose_btn.setMinimumWidth(96)
        self._choose_btn.clicked.connect(self._accept_selection)
        self._choose_btn.setVisible(False)
        primary_row.addWidget(self._choose_btn)

        self._copy_btn = QPushButton("复制链接")
        self._copy_btn.setObjectName("Ghost")
        self._copy_btn.setMinimumWidth(96)
        self._copy_btn.clicked.connect(self._copy_current)
        self._copy_btn.setVisible(False)
        primary_row.addWidget(self._copy_btn)

        primary_row.addStretch(1)

        close_btn = QPushButton("关闭")
        close_btn.setObjectName("Ghost")
        close_btn.clicked.connect(self.close)
        primary_row.addWidget(close_btn)

        action_row = QHBoxLayout()
        action_row.setSpacing(7)

        self._retry_btn = QPushButton("重新匹配")
        self._retry_btn.setObjectName("Ghost")
        self._retry_btn.clicked.connect(self._on_retry)
        action_row.addWidget(self._retry_btn)

        self._manual_btn = QPushButton("手动填写")
        self._manual_btn.setObjectName("Ghost")
        self._manual_btn.clicked.connect(self._on_manual)
        action_row.addWidget(self._manual_btn)

        self._search_btn = QPushButton("浏览器搜索")
        self._search_btn.setObjectName("Ghost")
        self._search_btn.clicked.connect(self._open_search)
        action_row.addWidget(self._search_btn)
        action_row.addStretch(1)

        root.addLayout(primary_row)
        root.addLayout(action_row)
        self._current_url = ""
        self._candidates: List[Dict[str, str]] = []

    # 由主窗口覆盖，接入控制器
    def retry_requested(self) -> None:  # pragma: no cover - 运行时替换
        pass

    def manual_requested(self) -> None:  # pragma: no cover - 运行时替换
        pass

    def _on_retry(self) -> None:
        self.show_loading()
        self.retry_requested()

    def _on_manual(self) -> None:
        self.manual_requested()

    def showEvent(self, event):
        super().showEvent(event)
        parent = self.parentWidget()
        if parent is not None:
            center = parent.geometry().center()
            frame = self.frameGeometry()
            frame.moveCenter(center)
            self.move(frame.topLeft())
        self.raise_()
        self.activateWindow()

    # ------------------------------------------------------------ 状态

    def show_loading(self) -> None:
        self._status.setText("正在查找官方招聘页面…")
        self._list.setVisible(False)
        self._choose_btn.setVisible(False)
        self._open_btn.setVisible(False)
        self._copy_btn.setVisible(False)

    def show_verified(self, url: str, page_type: str) -> None:
        self._current_url = url
        mapping = {"campus": "校园招聘页面", "career": "招聘主页", "homepage": "企业官网"}
        kind = mapping.get(page_type, "官方页面")
        self._status.setText("已匹配：%s\n%s" % (kind, url))
        self._list.setVisible(False)
        self._choose_btn.setVisible(False)
        self._open_btn.setVisible(True)
        self._copy_btn.setVisible(True)

    def _copy_current(self) -> None:
        url = self._current_url or self.selected_url()
        if not url:
            return
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(url)
        self._status.setText("已复制到剪贴板：\n%s\n（如果浏览器没弹出，粘贴到地址栏即可）" % url)

    def show_pending(self, message: str, candidates: List[Dict[str, str]]) -> None:
        self._candidates = candidates
        self._status.setText(message or "存在多个可能的企业页面，请确认")
        self._list.clear()
        for item in candidates:
            entry = QListWidgetItem("%s\n%s" % (item.get("title") or "未命名页面", item.get("url") or ""))
            entry.setData(Qt.UserRole, item.get("url") or "")
            self._list.addItem(entry)
        self._list.setVisible(bool(candidates))
        if candidates:
            self._list.setCurrentRow(0)
        self._choose_btn.setVisible(bool(candidates))
        self._open_btn.setVisible(False)
        self._copy_btn.setVisible(bool(candidates))

    def show_failure(self, message: str) -> None:
        self._status.setText(message or "没有找到可用的官方招聘页面")
        self._list.setVisible(False)
        self._choose_btn.setVisible(False)
        self._open_btn.setVisible(False)
        self._copy_btn.setVisible(False)

    def selected_url(self) -> str:
        item = self._list.currentItem()
        if item is None:
            return ""
        return str(item.data(Qt.UserRole) or "")

    def _accept_selection(self) -> None:
        url = self.selected_url()
        if url:
            chosen = self.chosen
            chosen(url)

    def _open_current(self) -> None:
        if self._current_url:
            self.open_url(self._current_url)

    def _open_search(self) -> None:
        self.open_url("https://cn.bing.com/search?q=" + quote(self.company + " 招聘 官网"))

    # 由主窗口注入
    def open_url(self, url: str) -> None:  # pragma: no cover
        pass

    def chosen(self, url: str) -> None:  # pragma: no cover
        pass
