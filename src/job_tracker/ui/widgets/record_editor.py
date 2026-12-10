"""新增 / 编辑投递记录的表单。"""
from __future__ import annotations

from datetime import date
from typing import List, Optional, Tuple

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...domain import status as st
from ...domain.models import RecordInput

PRESETS: List[Tuple[str, str]] = [
    ("投递中", st.APPLIED),
    ("笔试", st.TEST),
    ("一面", st.FIRST),
    ("二面", st.SECOND),
    ("三面", st.THIRD),
    ("发放offer", st.OFFER),
    ("未通过", st.REJECTED),
]
CUSTOM_KEY = "__custom__"
CATEGORY_CHOICES = [
    st.WAITING, st.TEST_CAT, st.INTERVIEW, st.APPROVAL, st.OFFER_CAT, st.ENDED, st.OTHER
]


class RecordEditorDialog(QDialog):
    """action: save / delete / cancel"""

    def __init__(self, controller, application=None, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.application = application
        self.action = "cancel"
        self.payload: Optional[RecordInput] = None
        self._editing = application is not None
        self._original_label = (application.status_label if application else "") or ""
        self._date_touched = False
        self._category_auto = True
        self._loading = True

        self.setWindowTitle("编辑投递" if self._editing else "新增投递")
        self.setMinimumWidth(420)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setSpacing(8)

        self.company_edit = QLineEdit()
        self.company_edit.setPlaceholderText("必填，例如 星海智能")
        form.addRow("公司名称", self.company_edit)

        self.position_edit = QLineEdit()
        self.position_edit.setPlaceholderText("必填，例如 算法工程师")
        form.addRow("岗位名称", self.position_edit)

        self.status_combo = QComboBox()
        self._fill_status_items()
        self.status_combo.currentIndexChanged.connect(self._on_status_changed)
        form.addRow("当前状态", self.status_combo)

        self.custom_edit = QLineEdit()
        self.custom_edit.setPlaceholderText("例如 六面 / HR面 / Offer审批中")
        self.custom_edit.textChanged.connect(self._on_custom_text)

        self.category_combo = QComboBox()
        for category in CATEGORY_CHOICES:
            self.category_combo.addItem(st.category_label(category), category)
        self.category_combo.currentIndexChanged.connect(self._on_category_changed)

        # 打包成一个整体，隐藏时不会留下空标签
        self.custom_box = QWidget()
        custom_form = QFormLayout(self.custom_box)
        custom_form.setContentsMargins(0, 0, 0, 0)
        custom_form.setLabelAlignment(Qt.AlignRight)
        custom_form.setSpacing(8)
        custom_form.addRow("自定义状态", self.custom_edit)
        custom_form.addRow("状态类别", self.category_combo)
        form.addRow(self.custom_box)

        self.applied_edit = QDateEdit()
        self.applied_edit.setCalendarPopup(True)
        self.applied_edit.setDisplayFormat("yyyy-MM-dd")
        self.applied_edit.setDate(QDate.currentDate())
        self.applied_edit.dateChanged.connect(self._on_applied_changed)
        form.addRow("投递日期", self.applied_edit)

        self.last_edit = QDateEdit()
        self.last_edit.setCalendarPopup(True)
        self.last_edit.setDisplayFormat("yyyy-MM-dd")
        self.last_edit.setDate(QDate.currentDate())
        self.last_edit.dateChanged.connect(self._on_last_changed)
        form.addRow("最新流程更新时间", self.last_edit)

        self.date_hint = QLabel("改状态会自动填今天；面试晚了几天可以在这里手动改回来。")
        self.date_hint.setObjectName("DialogHint")
        self.date_hint.setWordWrap(True)
        form.addRow("", self.date_hint)

        self.note_edit = QLineEdit()
        self.note_edit.setPlaceholderText("可选，只在本机与共享快照中显示")
        form.addRow("备注", self.note_edit)

        root.addLayout(form)

        self.error_label = QLabel("")
        self.error_label.setObjectName("WarningText")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        root.addWidget(self.error_label)

        buttons = QHBoxLayout()
        self.delete_btn = QPushButton("删除")
        self.delete_btn.setObjectName("Ghost")
        self.delete_btn.clicked.connect(self._on_delete)
        self.delete_btn.setVisible(self._editing)
        buttons.addWidget(self.delete_btn)
        buttons.addStretch(1)

        cancel = QPushButton("取消")
        cancel.setObjectName("Ghost")
        cancel.clicked.connect(self.reject)
        save = QPushButton("保存")
        save.setObjectName("Primary")
        save.clicked.connect(self._on_save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        root.addLayout(buttons)

        self._load()
        self._loading = False
        self._sync_visibility()

    # ------------------------------------------------------------ 初始化

    def _fill_status_items(self) -> None:
        self.status_combo.clear()
        for text, code in PRESETS:
            self.status_combo.addItem(text, code)
        seen = {text for text, _code in PRESETS}
        for entry in self.controller.custom_status_options():
            label = str(entry.get("label") or "")
            if not label or label in seen:
                continue
            seen.add(label)
            self.status_combo.addItem(label, "custom")
        self.status_combo.addItem("其他（自定义）…", CUSTOM_KEY)

    def _load(self) -> None:
        app = self.application
        today = QDate.currentDate()
        if app is None:
            self.applied_edit.setDate(today)
            self.last_edit.setDate(today)
            self._select_status("投递中", st.APPLIED)
            self._category_auto = True
            self._set_category(st.WAITING)
            self.company_edit.setFocus()
            return

        self.company_edit.setText(app.company)
        self.position_edit.setText(app.position)
        label = app.status_label or st.display_label(app.status_code, app.status_raw)
        self._select_status(label, app.status_code)
        category = app.status_category or st.category_of(label, app.status_code)
        self._set_category(category)
        if app.applied_date:
            self.applied_edit.setDate(QDate(app.applied_date.year, app.applied_date.month, app.applied_date.day))
        if app.status_start_date:
            self.last_edit.setDate(
                QDate(app.status_start_date.year, app.status_start_date.month, app.status_start_date.day)
            )
        self.note_edit.setText(app.note or "")
        self._date_touched = False

    def _select_status(self, label: str, code: str) -> None:
        index = self.status_combo.findText(label)
        if index >= 0:
            self.status_combo.setCurrentIndex(index)
            return
        if code in {c for _t, c in PRESETS}:
            index = self.status_combo.findData(code)
            if index >= 0:
                self.status_combo.setCurrentIndex(index)
                return
        # 自定义状态：选中“其他”并填入名称
        self.status_combo.setCurrentIndex(self.status_combo.findData(CUSTOM_KEY))
        self.custom_edit.setText(label)
        self._category_auto = False

    # ------------------------------------------------------------ 交互

    def _is_custom(self) -> bool:
        return self.status_combo.currentData() == CUSTOM_KEY

    def _current_label(self) -> str:
        if self._is_custom():
            return self.custom_edit.text().strip()
        return self.status_combo.currentText().strip()

    def _sync_visibility(self) -> None:
        self.custom_box.setVisible(self._is_custom())

    def _on_status_changed(self, _index: int) -> None:
        self._sync_visibility()
        if self._loading:
            return
        self._auto_update_date()
        if self._is_custom():
            self.custom_edit.setFocus()

    def _on_custom_text(self, text: str) -> None:
        if self._loading or not self._is_custom():
            return
        if self._category_auto:
            self._set_category(st.classify_label(text))
        if not self._date_touched:
            self._auto_update_date()

    def _on_category_changed(self, _index: int) -> None:
        if not self._loading:
            self._category_auto = False

    def _on_applied_changed(self, _date: QDate) -> None:
        if self._loading:
            return
        if not self._date_touched:
            self._auto_update_date()

    def _on_last_changed(self, _date: QDate) -> None:
        if self._loading:
            return
        self._date_touched = True

    def _auto_update_date(self) -> None:
        """状态真正变化时自动填今天；未变化时保持原值。"""
        label = self._current_label()
        changed = bool(self._original_label) and label != self._original_label
        if not self._editing:
            if self._category() == st.WAITING:
                self._set_last(self._date(self.applied_edit))
            else:
                self._set_last(date.today())
            return
        if changed:
            self._set_last(date.today())

    def _set_last(self, value: date) -> None:
        guard = self._loading
        self._loading = True
        self.last_edit.setDate(QDate(value.year, value.month, value.day))
        self._loading = guard
        self._date_touched = False

    def _set_category(self, category: str) -> None:
        index = self.category_combo.findData(category)
        if index >= 0:
            guard = self._loading
            self._loading = True
            self.category_combo.setCurrentIndex(index)
            self._loading = guard

    def _category(self) -> str:
        if self._is_custom():
            return str(self.category_combo.currentData() or st.OTHER)
        code = str(self.status_combo.currentData() or "")
        return st.category_for_code(code)

    @staticmethod
    def _date(widget: QDateEdit) -> date:
        value = widget.date()
        return date(value.year(), value.month(), value.day())

    # ------------------------------------------------------------ 保存

    def _show_error(self, text: str) -> None:
        self.error_label.setText(text)
        self.error_label.show()

    def _on_save(self) -> None:
        self.error_label.hide()
        company = self.company_edit.text().strip()
        position = self.position_edit.text().strip()
        if not company:
            self._show_error("公司名称不能为空")
            return
        if not position:
            self._show_error("岗位名称不能为空")
            return
        label = self._current_label()
        if not label:
            self._show_error("请选择状态，或填写自定义状态名称")
            return

        today = date.today()
        applied = self._date(self.applied_edit)
        last = self._date(self.last_edit)
        if applied > today:
            self._show_error("投递日期不能晚于今天")
            return
        if last > today:
            self._show_error("最新流程更新时间不能晚于今天")
            return
        if last < applied:
            self._show_error("最新流程更新时间不能早于投递日期")
            return

        self.payload = RecordInput(
            company=company,
            position=position,
            status_label=label,
            status_category=self._category(),
            applied_date=applied,
            last_update_date=last,
            note=self.note_edit.text().strip(),
            uid=self.application.uid if self.application else None,
            status_was_edited=label != self._original_label if self._editing else True,
            date_was_edited=self._date_touched,
        )
        self.action = "save"
        self.accept()

    def _on_delete(self) -> None:
        if not self._editing:
            return
        confirm = QMessageBox.question(
            self,
            "删除记录",
            "确定删除「%s / %s」吗？\n删除后无法从挂件恢复（会保留一份数据库备份）。" %
            (self.application.company, self.application.position),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if confirm != QMessageBox.Yes:
            return
        self.action = "delete"
        self.accept()
