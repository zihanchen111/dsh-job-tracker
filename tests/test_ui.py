from datetime import date

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon, QToolTip

from job_tracker.app import Controller
from job_tracker.domain import sorting
from job_tracker.domain.models import RecordView
from job_tracker.ui import theme
from job_tracker.ui.main_window import MainWindow
from job_tracker.ui.widgets.link_dialog import LinkDialog
from job_tracker.ui.widgets.record_card import RecordCard


def _window(qtbot, tmp_path, rows, today=None, settings=None):
    app = QApplication.instance() or QApplication([])
    workbook = tmp_path / "ui.xlsx"
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.append(["公司", "岗位", "流程", "投递日期", "状态更新日期"])
    for row in rows:
        sheet.append(list(row))
    book.save(workbook)

    controller = Controller(app, tmp_path / "ui.db")
    controller.settings.set("excel_path", str(workbook))
    controller.settings.set("link_autofill", False)
    for key, value in (settings or {}).items():
        controller.settings.set(key, value)
    controller.sync.sync(workbook, kind="manual", force=True, today=today or date.today())
    controller.reload_views()

    window = MainWindow(controller)
    qtbot.addWidget(window)
    window.show()
    return controller, window


def test_window_renders_cards(qtbot, tmp_path):
    controller, window = _window(
        qtbot,
        tmp_path,
        [
            ["A公司", "后端", "投递中", "2026-12-01"],
            ["B公司", "前端", "一面", "2026-11-01"],
        ],
    )
    try:
        assert len(window._cards) == 2
        assert window._stat_cards["total"]._value.text() == "2"
        assert window._stat_cards["active"]._value.text() == "2"
    finally:
        controller.shutdown()


def test_filter_by_status(qtbot, tmp_path):
    controller, window = _window(
        qtbot,
        tmp_path,
        [
            ["A公司", "后端", "投递中", "2026-12-01"],
            ["B公司", "前端", "一面", "2026-11-01"],
        ],
    )
    try:
        window.filter_bar.set_state(
            {"status": "interview", "query": "", "hide_ended": False, "long_wait": False,
             "sort": sorting.SORT_RECENT}
        )
        window._on_filter_changed()
        assert len(window._cards) == 1
        assert window._cards[0]._view.company == "B公司"
    finally:
        controller.shutdown()


def test_search_and_hide_ended(qtbot, tmp_path):
    controller, window = _window(
        qtbot,
        tmp_path,
        [
            ["A公司", "后端", "投递中", "2026-12-01"],
            ["B公司", "前端", "被拒", "2026-11-01"],
        ],
    )
    try:
        window.filter_bar.set_state(
            {"status": "全部", "query": "", "hide_ended": True, "long_wait": False,
             "sort": sorting.SORT_RECENT}
        )
        window._on_filter_changed()
        assert len(window._cards) == 1

        window.filter_bar.set_state(
            {"status": "全部", "query": "B公司", "hide_ended": False, "long_wait": False,
             "sort": sorting.SORT_RECENT}
        )
        window._on_filter_changed()
        assert len(window._cards) == 1
        assert window._cards[0]._view.company == "B公司"
    finally:
        controller.shutdown()


def test_compact_mode_hides_sections(qtbot, tmp_path):
    controller, window = _window(qtbot, tmp_path, [["A公司", "后端", "投递中", "2026-12-01"]])
    try:
        window._toggle_compact(True)
        assert window.scroll.isVisible() is False
        assert window.filter_bar.isVisible() is False
        window._toggle_compact(False)
        assert window.filter_bar.isVisible() is True
    finally:
        controller.shutdown()


def test_geometry_is_persisted(qtbot, tmp_path):
    controller, window = _window(qtbot, tmp_path, [["A公司", "后端", "投递中", "2026-12-01"]])
    try:
        window.setGeometry(100, 120, 440, 600)
        window._save_geometry()
        stored = controller.settings.get("window_geometry")
        assert stored == "100,120,440,600"
    finally:
        controller.shutdown()


def test_file_watcher_emits_after_save(qtbot, tmp_path):
    """保存 Excel 后，监听器应合并多次写入事件并只发一次通知。"""
    import time

    from job_tracker.excel.watcher import ExcelWatcher

    path = tmp_path / "watch.xlsx"
    path.write_bytes(b"interview")
    watcher = ExcelWatcher(path, debounce_ms=300)
    watcher.start()
    try:
        with qtbot.waitSignal(watcher.changed, timeout=6000):
            time.sleep(0.25)
            path.write_bytes(b"second")
    finally:
        watcher.stop()


def test_empty_hint_is_removed_after_filter_reset(qtbot, tmp_path):
    controller, window = _window(qtbot, tmp_path, [["A公司", "后端", "投递中", "2026-12-01"]])
    try:
        window.filter_bar.set_state(
            {"status": "offer", "query": "", "hide_ended": False, "long_wait": False,
             "sort": sorting.SORT_RECENT}
        )
        window._on_filter_changed()
        assert len(window._cards) == 0
        assert window._empty_hint is not None

        window.filter_bar.set_state(
            {"status": "全部", "query": "", "hide_ended": False, "long_wait": False,
             "sort": sorting.SORT_RECENT}
        )
        window._on_filter_changed()
        assert len(window._cards) == 1
        assert getattr(window, "_empty_hint", None) is None
    finally:
        controller.shutdown()


def _record(**overrides):
    base = dict(
        uid="u1",
        company="A公司",
        position="后端",
        status_code="applied",
        status_raw="投递中",
        status_valid=True,
        status_start_date=date(2026, 12, 1),
        status_date_known=True,
        applied_date=date(2026, 12, 1),
        waiting_days=2,
        long_wait=False,
        note="",
        link_url="",
        link_status="",
    )
    base.update(overrides)
    return RecordView(**base)


def test_card_click_opens_verified_link(qtbot):
    card = RecordCard(_record(link_url="https://a.example.com/careers", link_status="verified"))
    qtbot.addWidget(card)
    opened = []
    card.open_link.connect(opened.append)
    card._on_company_clicked()
    card._link_badge.clicked.emit()
    assert opened == ["https://a.example.com/careers"] * 2


def test_card_without_link_requests_lookup(qtbot):
    card = RecordCard(_record())
    qtbot.addWidget(card)
    requested = []
    card.request_link.connect(requested.append)
    card._on_company_clicked()
    assert requested == ["A公司"]


def test_settings_dialog_switches_source_mode(qtbot, tmp_path):
    from job_tracker.ui.settings_dialog import SettingsDialog

    controller, window = _window(qtbot, tmp_path, [["A公司", "后端", "投递中", "2026-12-01"]])
    try:
        dialog = SettingsDialog(controller)
        qtbot.addWidget(dialog)
        dialog.remote_radio.setChecked(True)
        assert dialog.local_group.isHidden() is True
        assert dialog.remote_group.isHidden() is False
        dialog.local_radio.setChecked(True)
        assert dialog.local_group.isHidden() is False
        assert dialog.remote_group.isHidden() is True
    finally:
        controller.shutdown()


def test_card_shows_applied_date(qtbot, tmp_path):
    controller, window = _window(
        qtbot, tmp_path, [["A公司", "后端", "投递中", "2026-11-20"]], today=date(2026, 12, 3)
    )
    try:
        card = window._cards[0]
        text = card._dates.text()
        assert "投递日期 2026-11-20" in text
    finally:
        controller.shutdown()


def test_card_marks_missing_applied_date(qtbot, tmp_path):
    controller, window = _window(qtbot, tmp_path, [["A公司", "后端", "投递中", ""]])
    try:
        assert "投递日期 未填写" in window._cards[0]._dates.text()
    finally:
        controller.shutdown()


def test_tray_unavailable_minimizes_instead_of_hiding(qtbot, tmp_path, monkeypatch):
    controller, window = _window(qtbot, tmp_path, [["A公司", "后端", "投递中", "2026-12-01"]])
    try:
        monkeypatch.setattr(
            QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: False)
        )
        monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
        window._hide_to_tray()
        assert window.isVisible(), "没有托盘时窗口必须留在任务栏"
        assert window.isMinimized()
    finally:
        controller.shutdown()


def test_minimize_button_minimizes_not_hides(qtbot, tmp_path):
    controller, window = _window(qtbot, tmp_path, [["A公司", "后端", "投递中", "2026-12-01"]])
    try:
        window._minimize_to_taskbar()
        assert window.isVisible()
        assert window.isMinimized()
    finally:
        controller.shutdown()


def test_light_palette_is_forced():
    palette = theme.light_palette()
    assert palette.color(QPalette.Window).name().lower() == theme.PAGE.lower()
    assert palette.color(QPalette.Text).name().lower() == theme.TEXT.lower()
    assert palette.color(QPalette.Base).name().lower() == "#ffffff"


def test_link_dialog_selection_callback(qtbot):
    dialog = LinkDialog("A公司")
    qtbot.addWidget(dialog)
    chosen = []
    dialog.chosen = chosen.append
    dialog.show_pending(
        "请确认", [{"url": "https://a.example.com/", "title": "A公司官网"}]
    )
    assert dialog._choose_btn.isVisible() or not dialog.isVisible()
    dialog._accept_selection()
    assert chosen == ["https://a.example.com/"]


def test_link_dialog_copy_link(qtbot):
    dialog = LinkDialog("A公司")
    qtbot.addWidget(dialog)
    dialog.show_verified("https://a.example.com/careers", "campus")
    dialog._copy_current()
    assert QApplication.clipboard().text() == "https://a.example.com/careers"
    assert dialog._copy_btn.isVisible() or not dialog.isVisible()


def test_tooltip_theme_is_light(qtbot):
    from job_tracker.__main__ import _install_tooltip_theme

    _install_tooltip_theme()
    palette = QToolTip.palette()
    assert palette.color(QPalette.ToolTipBase).name().lower() == "#ffffff"
    assert palette.color(QPalette.ToolTipText).name().lower() == theme.TEXT.lower()


def test_stylesheet_covers_tooltip():
    css = theme.stylesheet()
    assert "QToolTip" in css
    assert "background-color: #FFFFFF" in css


def test_styled_menu_is_light():
    from job_tracker.ui.theme import MENU_QSS

    menu = theme.styled_menu()
    assert menu.palette().color(QPalette.Window).name().lower() == "#ffffff"
    assert "background-color: #FFFFFF" in MENU_QSS
    assert "color: #1F2329" in MENU_QSS


def test_hover_tip_shows_and_hides(qtbot):
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QLabel

    from job_tracker.ui.widgets.hover_tip import attach_hover_tip

    label = QLabel("星海智能")
    qtbot.addWidget(label)
    label.show()
    attach_hover_tip(label, lambda: "点击打开官方招聘页面\nhttps://example.com/join1.html")

    QApplication.sendEvent(label, QEvent(QEvent.Enter))
    tip = label._hover_filter.tip
    assert tip is not None
    assert tip.isVisible()
    assert "example.com" in tip._label.text()

    QApplication.sendEvent(label, QEvent(QEvent.Leave))
    assert not tip.isVisible()


def test_editor_defaults_and_custom_status(qtbot, tmp_path):
    from job_tracker.ui.widgets.record_editor import CUSTOM_KEY, RecordEditorDialog

    app = QApplication.instance() or QApplication([])
    controller = Controller(app, tmp_path / "editor.db")
    try:
        dialog = RecordEditorDialog(controller, None)
        qtbot.addWidget(dialog)
        dialog.company_edit.setText("A公司")
        dialog.position_edit.setText("后端")
        dialog._on_save()
        assert dialog.action == "save"
        payload = dialog.payload
        assert payload.status_label == "投递中"
        assert payload.status_category == "waiting"
        assert payload.applied_date == date.today()

        dialog2 = RecordEditorDialog(controller, None)
        qtbot.addWidget(dialog2)
        dialog2.company_edit.setText("B公司")
        dialog2.position_edit.setText("算法")
        dialog2.status_combo.setCurrentIndex(dialog2.status_combo.findData(CUSTOM_KEY))
        dialog2.custom_edit.setText("六面")
        assert dialog2.category_combo.currentData() == "interview"
        dialog2._on_save()
        assert dialog2.action == "save"
        assert dialog2.payload.status_label == "六面"
        assert dialog2.payload.status_category == "interview"
    finally:
        controller.shutdown()


def test_view_mode_hides_edit_entries(qtbot, tmp_path):
    app = QApplication.instance() or QApplication([])
    controller = Controller(app, tmp_path / "view.db")
    try:
        controller.settings.set("app_role", "view")
        from job_tracker.domain.models import RecordInput

        controller.records.create(
            RecordInput(company="A公司", position="后端", status_label="投递中",
                        status_category="waiting", applied_date=date.today(),
                        last_update_date=date.today())
        )
        controller.reload_views()
        window = MainWindow(controller)
        qtbot.addWidget(window)
        window.show()
        assert window._titlebar.add_btn.isHidden()
        assert window._cards
        assert not hasattr(window._cards[0], "_edit_btn")
        assert controller.can_edit() is False
    finally:
        controller.shutdown()


def test_empty_list_shows_hint(qtbot, tmp_path):
    controller, window = _window(qtbot, tmp_path, [])
    try:
        assert window._cards == []
        assert any(
            window._list_layout.itemAt(i).widget() is not None
            for i in range(window._list_layout.count())
        )
    finally:
        controller.shutdown()

