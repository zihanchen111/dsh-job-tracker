"""视觉主题：柔和、低饱和度、明亮。"""
from __future__ import annotations

from PySide6.QtGui import QColor, QPalette

TEXT = "#1F2329"
SUBTEXT = "#6B7280"
MUTED = "#9AA1AA"
CARD = "#FFFFFF"
PAGE = "#F7F8FA"
BORDER = "#E8EAED"
ACCENT = "#3B82C4"
AMBER_BG = "#FBEFD6"
AMBER_FG = "#B5811F"

FONT_FAMILY = '"Microsoft YaHei UI", "Segoe UI", "Microsoft YaHei", sans-serif'

AVATAR_COLORS = [
    ("#E8F1FB", "#3B82C4"),
    ("#E6F7EE", "#3FA97A"),
    ("#EFEAFB", "#7A66C9"),
    ("#FDF0E3", "#C08A3E"),
    ("#E7F4F8", "#2E8CA8"),
    ("#F3EDF7", "#8E6BB0"),
    ("#ECF3E7", "#6F9B4E"),
    ("#FDECEC", "#B96A6A"),
]


MENU_QSS = """
QMenu {
    background-color: #FFFFFF;
    color: #1F2329;
    border: 1px solid #E3E6EB;
    padding: 4px;
}
QMenu::item {
    background-color: transparent;
    color: #1F2329;
    padding: 6px 22px 6px 14px;
}
QMenu::item:selected {
    background-color: #EEF4FB;
    color: #1F2329;
}
QMenu::item:disabled {
    color: #9AA1AA;
}
QMenu::separator {
    height: 1px;
    background-color: #EEF0F3;
    margin: 4px 8px;
}
"""


def styled_menu(parent=None):
    """菜单也固定浅色：不吃系统深色主题，避免黑底黑字。"""
    from PySide6.QtWidgets import QMenu

    palette = light_palette()
    palette.setColor(QPalette.Window, QColor("#FFFFFF"))
    palette.setColor(QPalette.Base, QColor("#FFFFFF"))
    menu = QMenu(parent)
    menu.setPalette(palette)
    menu.setStyleSheet(MENU_QSS)
    return menu


def light_palette() -> QPalette:
    """强制浅色调色板：即使用户系统是深色模式，界面也不会变成黑底黑字。"""
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(PAGE))
    palette.setColor(QPalette.WindowText, QColor(TEXT))
    palette.setColor(QPalette.Base, QColor("#FFFFFF"))
    palette.setColor(QPalette.AlternateBase, QColor("#F5F6F8"))
    palette.setColor(QPalette.Text, QColor(TEXT))
    palette.setColor(QPalette.Button, QColor("#F3F4F6"))
    palette.setColor(QPalette.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.BrightText, QColor("#FFFFFF"))
    palette.setColor(QPalette.Highlight, QColor("#DCE9F7"))
    palette.setColor(QPalette.HighlightedText, QColor(TEXT))
    palette.setColor(QPalette.ToolTipBase, QColor("#FFFFFF"))
    palette.setColor(QPalette.ToolTipText, QColor(TEXT))
    palette.setColor(QPalette.PlaceholderText, QColor(MUTED))
    palette.setColor(QPalette.Link, QColor(ACCENT))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor(MUTED))
    return palette


def tooltip_font():
    from PySide6.QtGui import QFont

    font = QFont("Microsoft YaHei UI")
    font.setPixelSize(12)
    return font


def stylesheet() -> str:
    return """
    QWidget {
        font-family: %(font)s;
        font-size: 13px;
        color: %(text)s;
    }
    #RootFrame {
        background: %(card)s;
        border: 1px solid %(border)s;
        border-radius: 14px;
    }
    #TitleBar { background: transparent; }
    #AppTitle { font-size: 16px; font-weight: 600; color: %(text)s; }
    #Slogan { font-size: 11px; color: %(muted)s; }
    #SyncDot { font-size: 11px; color: %(subtext)s; }
    QToolButton#TitleButton {
        background: transparent; border: none; border-radius: 6px;
        padding: 3px;
    }
    QToolButton#TitleButton:hover { background: #F0F2F5; }
    QToolButton#TitleButton:pressed { background: #E4E7EB; }
    QToolButton#AddButton {
        background: #3B82C4; color: #FFFFFF; border-radius: 11px; padding: 2px;
    }
    QToolButton#AddButton:hover { background: #3373AE; }
    QToolButton#CardAction {
        background: transparent; border: none; border-radius: 5px; padding: 1px;
    }
    QToolButton#CardAction:hover { background: #F0F2F5; }

    #StatCard {
        background: %(page)s;
        border: 1px solid #EEF0F3;
        border-radius: 10px;
    }
    #StatValue { font-size: 22px; font-weight: 600; color: %(text)s; }
    #StatName { font-size: 11px; color: %(subtext)s; }

    QPushButton#Chip {
        background: #F3F4F6; color: %(subtext)s; border: 1px solid transparent;
        border-radius: 11px; padding: 3px 6px; font-size: 11px;
    }
    QPushButton#Chip:hover { background: #ECEEF1; }
    QPushButton#Chip:checked {
        background: #1F2329; color: #FFFFFF; border-color: #1F2329;
    }
    QPushButton#ChipAmber {
        background: #F5F6F8; color: %(subtext)s; border: 1px solid %(border)s;
        border-radius: 11px; padding: 4px 9px; font-size: 11px;
    }
    QPushButton#ChipAmber:hover { background: #ECEEF1; }
    QPushButton#ChipAmber:checked {
        background: %(amber_bg)s; color: %(amber_fg)s; border-color: #EBD5A9;
    }

    #SearchBox {
        background: #F5F6F8; border: 1px solid %(border)s; border-radius: 9px;
        padding: 4px 8px; font-size: 12px;
    }
    #SearchBox:focus { border-color: %(accent)s; background: #FFFFFF; }
    QComboBox#SortBox {
        background: #F5F6F8; border: 1px solid %(border)s; border-radius: 9px;
        padding: 3px 6px; font-size: 11px; color: %(subtext)s;
    }
    QComboBox#SortBox::drop-down { border: none; width: 14px; }
    QComboBox#SortBox QAbstractItemView {
        border: 1px solid %(border)s; background: #FFFFFF; selection-background-color: #EEF4FB;
        selection-color: %(text)s; outline: 0;
    }
    QCheckBox#EndedBox { font-size: 11px; color: %(subtext)s; spacing: 5px; }
    QCheckBox#EndedBox::indicator {
        width: 13px; height: 13px; border-radius: 4px;
        border: 1px solid #D3D7DD; background: #FFFFFF;
    }
    QCheckBox#EndedBox::indicator:checked {
        background: %(accent)s; border-color: %(accent)s;
    }

    #RecordCard {
        background: #FFFFFF;
        border: 1px solid #EDEFF2;
        border-radius: 12px;
    }
    #RecordCard:hover { border-color: #D7DDE5; background: #FCFDFE; }
    #CompanyName { font-size: 14px; font-weight: 600; color: %(text)s; }
    #CompanyName:hover { color: %(accent)s; }
    #Position { font-size: 12px; color: %(subtext)s; }
    #MetaText { font-size: 11px; color: %(muted)s; }
    #EmptyHint { font-size: 12px; color: %(muted)s; }
    #WarningText { font-size: 11px; color: %(amber_fg)s; }

    #Footer { background: transparent; }
    #FooterText { font-size: 11px; color: %(muted)s; }

    QScrollArea { background: transparent; border: none; }
    QScrollArea > QWidget > QWidget { background: transparent; }
    QScrollBar:vertical {
        background: transparent; width: 7px; margin: 2px 0 2px 0;
    }
    QScrollBar::handle:vertical {
        background: #D5D9DF; border-radius: 3px; min-height: 24px;
    }
    QScrollBar::handle:vertical:hover { background: #C2C8D0; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }

    QMenu {
        background: #FFFFFF; border: 1px solid %(border)s; border-radius: 8px;
        padding: 5px; font-size: 12px;
    }
    QMenu::item { padding: 6px 18px 6px 14px; border-radius: 5px; }
    QMenu::item:selected { background: #EEF4FB; color: %(text)s; }
    QMenu::separator { height: 1px; background: #EEF0F3; margin: 4px 8px; }

    QDialog { background: %(card)s; }
    QMessageBox, QInputDialog { background: #FFFFFF; }
    QMessageBox QLabel, QInputDialog QLabel { color: %(text)s; }
    QGroupBox {
        border: 1px solid %(border)s; border-radius: 8px;
        margin-top: 12px; padding: 10px 6px 4px 6px; font-size: 12px;
    }
    QGroupBox::title {
        subcontrol-origin: margin; left: 10px; padding: 0 4px; color: %(subtext)s;
    }
    QPushButton {
        background: #F3F4F6; color: %(text)s; border: 1px solid %(border)s;
        border-radius: 8px; padding: 5px 12px; font-size: 12px;
    }
    QPushButton:hover { background: #ECEEF1; }
    QPushButton:disabled { color: %(muted)s; background: #F7F8FA; }
    QToolTip {
        background-color: #FFFFFF; color: %(text)s;
        border: 1px solid %(border)s; border-radius: 6px;
        padding: 6px 9px; font-size: 11px;
    }
    QListWidget::item { color: %(text)s; padding: 3px 4px; }
    QListWidget::item:selected { background: #EEF4FB; color: %(text)s; }
    QLabel#DialogTitle { font-size: 15px; font-weight: 600; }
    QLabel#DialogHint { font-size: 11px; color: %(subtext)s; }
    QLineEdit, QSpinBox {
        background: #F7F8FA; border: 1px solid %(border)s; border-radius: 8px;
        padding: 5px 8px; font-size: 12px;
    }
    QLineEdit:focus, QSpinBox:focus { border-color: %(accent)s; background: #FFFFFF; }
    QPushButton#Primary {
        background: #1F2329; color: #FFFFFF; border: none; border-radius: 8px;
        padding: 6px 14px; font-size: 12px;
    }
    QPushButton#Primary:hover { background: #333A42; }
    QPushButton#Ghost {
        background: #F3F4F6; color: %(subtext)s; border: 1px solid %(border)s;
        border-radius: 8px; padding: 6px 14px; font-size: 12px;
    }
    QPushButton#Ghost:hover { background: #ECEEF1; }
    QListWidget {
        border: 1px solid %(border)s; border-radius: 8px; background: #FBFCFD;
        font-size: 12px;
    }
    """ % {
        "font": FONT_FAMILY,
        "text": TEXT,
        "subtext": SUBTEXT,
        "muted": MUTED,
        "card": CARD,
        "page": PAGE,
        "border": BORDER,
        "accent": ACCENT,
        "amber_bg": AMBER_BG,
        "amber_fg": AMBER_FG,
    }


def pill_style(bg: str, fg: str, font_size: int = 11) -> str:
    return (
        "background: %s; color: %s; border-radius: 9px; padding: 2px 8px;"
        " font-size: %dpx;" % (bg, fg, font_size)
    )
