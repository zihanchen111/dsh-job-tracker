"""筛选条：状态 Chips + 搜索 + 排序 + 隐藏已结束。"""
from __future__ import annotations

from typing import Dict

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...domain import status as st
from ...domain.sorting import SORT_LABELS, SORT_RECENT
from .. import theme

FILTER_ALL = "全部"
CHIP_COLUMNS = 4

FILTER_LABELS = {
    st.WAITING: "投递中",
    st.TEST_CAT: "笔试",
    st.INTERVIEW: "面试",
    st.APPROVAL: "审批中",
    st.OFFER_CAT: "Offer",
    st.ENDED: "已结束",
}


class FilterBar(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._building = False
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(7)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(5)
        grid.setVerticalSpacing(5)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._chips: Dict[str, QPushButton] = {}

        items = [(FILTER_ALL, FILTER_ALL)]
        for category in st.FILTER_CATEGORIES:
            items.append((FILTER_LABELS.get(category, st.category_label(category)), category))

        for index, (label, code) in enumerate(items):
            button = self._make_chip(label, code)
            grid.addWidget(button, index // CHIP_COLUMNS, index % CHIP_COLUMNS)
        for column in range(CHIP_COLUMNS):
            grid.setColumnStretch(column, 1)
        root.addLayout(grid)

        second = QHBoxLayout()
        second.setContentsMargins(0, 0, 0, 0)
        second.setSpacing(6)

        self._search = QLineEdit()
        self._search.setObjectName("SearchBox")
        self._search.setPlaceholderText("搜索公司或岗位")
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._emit)
        second.addWidget(self._search, 1)

        self._long_wait = QPushButton("长时等待")
        self._long_wait.setObjectName("ChipAmber")
        self._long_wait.setCheckable(True)
        self._long_wait.setCursor(Qt.PointingHandCursor)
        self._long_wait.clicked.connect(self._emit)
        second.addWidget(self._long_wait, 0)

        self._sort = QComboBox()
        self._sort.setObjectName("SortBox")
        for key, label in SORT_LABELS.items():
            self._sort.addItem(label, key)
        self._sort.currentIndexChanged.connect(self._emit)
        second.addWidget(self._sort, 0)

        self._hide_ended = QCheckBox("隐藏已结束")
        self._hide_ended.setObjectName("EndedBox")
        self._hide_ended.stateChanged.connect(self._emit)
        second.addWidget(self._hide_ended, 0)

        root.addLayout(second)
        self._group.buttonClicked.connect(self._emit)

    # ------------------------------------------------------------ 内部

    def _make_chip(self, label: str, key: str) -> QPushButton:
        button = QPushButton(label)
        button.setObjectName("Chip")
        button.setCheckable(True)
        button.setCursor(Qt.PointingHandCursor)
        button.setProperty("filterKey", key)
        button.setMinimumHeight(22)
        self._group.addButton(button)
        self._chips[key] = button
        if key == FILTER_ALL:
            button.setChecked(True)
        return button

    def _emit(self, *_args) -> None:
        if self._building:
            return
        self.changed.emit()

    # ------------------------------------------------------------ 状态

    def state(self) -> Dict[str, object]:
        checked = self._group.checkedButton()
        status_key = checked.property("filterKey") if checked else FILTER_ALL
        return {
            "status": status_key or FILTER_ALL,
            "query": self._search.text().strip(),
            "hide_ended": self._hide_ended.isChecked(),
            "long_wait": self._long_wait.isChecked(),
            "sort": self._sort.currentData() or SORT_RECENT,
        }

    def set_state(self, state: Dict[str, object]) -> None:
        self._building = True
        try:
            status_key = str(state.get("status") or FILTER_ALL)
            if status_key not in self._chips:
                # 兼容旧版本保存的状态码（applied/first/...）
                status_key = st.category_for_code(status_key) if status_key in st.STATUS_LABEL else FILTER_ALL
            button = self._chips.get(status_key) or self._chips[FILTER_ALL]
            button.setChecked(True)
            self._search.setText(str(state.get("query") or ""))
            self._hide_ended.setChecked(bool(state.get("hide_ended")))
            self._long_wait.setChecked(bool(state.get("long_wait")))
            sort_key = str(state.get("sort") or SORT_RECENT)
            index = self._sort.findData(sort_key)
            if index >= 0:
                self._sort.setCurrentIndex(index)
        finally:
            self._building = False
