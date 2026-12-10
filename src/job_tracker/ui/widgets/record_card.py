"""单条投递记录卡片。"""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ...domain import status as st
from ...domain.models import RecordView
from ...domain.waiting import human_recency
from .. import icons, theme
from .hover_tip import attach_hover_tip
from .status_pill import StatusPill


class ClickableLabel(QLabel):
    clicked = Signal()

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setCursor(QCursor(Qt.PointingHandCursor))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class RecordCard(QFrame):
    open_link = Signal(str)          # url
    request_link = Signal(str)       # company
    edit_record = Signal(str)        # uid
    delete_record = Signal(str)      # uid
    copy_company = Signal(str)

    def __init__(self, view: RecordView, editable: bool = True, parent=None):
        super().__init__(parent)
        self.setObjectName("RecordCard")
        self._view = view
        self._editable = editable
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        root = QHBoxLayout(self)
        root.setContentsMargins(12, 11, 12, 11)
        root.setSpacing(10)

        self._avatar = QLabel()
        self._avatar.setPixmap(icons.avatar_pixmap(view.company, 36))
        self._avatar.setFixedSize(36, 36)
        root.addWidget(self._avatar, 0, Qt.AlignTop)

        column = QVBoxLayout()
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        column.setSizeConstraint(QVBoxLayout.SetMinimumSize)

        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(5)

        self._company = ClickableLabel(view.company or "（未命名公司）")
        self._company.setObjectName("CompanyName")
        self._company.clicked.connect(self._on_company_clicked)
        attach_hover_tip(self._company, self._link_tooltip)
        title_row.addWidget(self._company, 0)

        self._link_badge = ClickableLabel()
        self._link_badge.setFixedSize(12, 12)
        self._link_badge.setPixmap(icons.link_badge_pixmap(self._link_color()))
        self._link_badge.clicked.connect(self._on_company_clicked)
        attach_hover_tip(self._link_badge, self._link_tooltip)
        title_row.addWidget(self._link_badge, 0)

        title_row.addStretch(1)

        if self._editable:
            self._edit_btn = QToolButton()
            self._edit_btn.setObjectName("CardAction")
            self._edit_btn.setCursor(Qt.PointingHandCursor)
            self._edit_btn.setFixedSize(20, 20)
            self._edit_btn.setIcon(icons.glyph_icon("✎", theme.SUBTEXT, 13))
            attach_hover_tip(self._edit_btn, lambda: "编辑这条记录")
            self._edit_btn.clicked.connect(lambda: self.edit_record.emit(self._view.uid))
            title_row.addWidget(self._edit_btn, 0)

        self._meta = QLabel(self._meta_text())
        self._meta.setObjectName("MetaText")
        title_row.addWidget(self._meta, 0, Qt.AlignRight | Qt.AlignVCenter)
        column.addLayout(title_row)

        position = view.position or "岗位未填写"
        self._position = QLabel(position)
        self._position.setObjectName("Position")
        column.addWidget(self._position)

        badge_row = QHBoxLayout()
        badge_row.setContentsMargins(0, 1, 0, 0)
        badge_row.setSpacing(6)

        category = view.status_category or st.category_for_code(view.status_code)
        bg, fg = st.color_for(view.status_code, category)
        label_text = view.status_label or st.display_label(view.status_code, view.status_raw)
        self._status_pill = StatusPill(label_text, bg, fg)
        badge_row.addWidget(self._status_pill, 0)

        self._wait_pill = StatusPill("")
        badge_row.addWidget(self._wait_pill, 0)
        if view.long_wait and view.waiting_days is not None:
            self._wait_pill.configure(
                "长时等待 · %d天" % view.waiting_days, theme.AMBER_BG, theme.AMBER_FG
            )
            self._wait_pill.show()
        else:
            self._wait_pill.hide()

        if not view.status_valid:
            warning = QLabel("状态待确认")
            warning.setObjectName("WarningText")
            badge_row.addWidget(warning, 0)

        badge_row.addStretch(1)
        column.addLayout(badge_row)

        self._dates = QLabel(self._date_line())
        self._dates.setObjectName("MetaText")
        self._dates.setWordWrap(True)
        column.addWidget(self._dates)

        root.addLayout(column, 1)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_menu)

    # ------------------------------------------------------------ 展示

    def _link_color(self) -> str:
        if self._view.link_url:
            return theme.ACCENT
        if self._view.link_status == "pending_confirm":
            return theme.AMBER_FG
        return "#C4C9D0"

    def _link_tooltip(self) -> str:
        if self._view.link_url and self._view.link_status == "verified":
            return "点击打开官方招聘页面\n%s\n右键可复制链接" % self._view.link_url
        if self._view.link_status == "pending_confirm":
            return "链接待确认：点击选择正确的官方页面"
        return "点击查找该企业的官方招聘页面"

    def _meta_text(self) -> str:
        if not self._view.status_date_known:
            return "计时自导入"
        return human_recency(self._view.status_start_date)

    def _date_line(self) -> str:
        """明确区分两个日期，父母端也不会混淆。"""
        applied = self._view.applied_date
        last = self._view.last_update_date or self._view.status_start_date
        applied_text = applied.strftime("%Y-%m-%d") if applied else "未填写"
        last_text = last.strftime("%Y-%m-%d") if last else "未填写"
        return "投递日期 %s · 最新流程更新 %s" % (applied_text, last_text)

    # ------------------------------------------------------------ 交互

    def _on_company_clicked(self) -> None:
        if self._view.link_url and self._view.link_status == "verified":
            self.open_link.emit(self._view.link_url)
        else:
            self.request_link.emit(self._view.company)

    def _copy_link(self) -> None:
        if self._view.link_url:
            QApplication.clipboard().setText(self._view.link_url)

    def _on_menu(self, pos: QPoint) -> None:
        menu = theme.styled_menu(self)
        if self._view.link_url and self._view.link_status == "verified":
            menu.addAction("打开招聘页面", lambda: self.open_link.emit(self._view.link_url))
            menu.addAction("复制招聘链接", self._copy_link)
        menu.addAction("查找/更换招聘链接", lambda: self.request_link.emit(self._view.company))
        menu.addSeparator()
        if self._editable:
            menu.addAction("编辑记录", lambda: self.edit_record.emit(self._view.uid))
            menu.addAction("删除记录", lambda: self.delete_record.emit(self._view.uid))
        menu.addAction("复制公司名称", lambda: self.copy_company.emit(self._view.company))
        menu.exec(self.mapToGlobal(pos))
