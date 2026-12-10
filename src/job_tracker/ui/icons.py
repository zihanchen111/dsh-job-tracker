"""程序化绘制的图标：不下载 Logo，也不依赖外部图片资源。"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

from ..domain.identity import color_bucket, initial_of
from . import theme


def _pixmap(size: int, ratio: float = 2.0) -> QPixmap:
    pixmap = QPixmap(int(size * ratio), int(size * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.transparent)
    return pixmap


def avatar_pixmap(company: str, size: int = 36) -> QPixmap:
    bg, fg = theme.AVATAR_COLORS[color_bucket(company, len(theme.AVATAR_COLORS))]
    pixmap = _pixmap(size)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(bg))
    radius = size * 0.34
    painter.drawRoundedRect(QRectF(0, 0, size, size), radius, radius)
    painter.setPen(QColor(fg))
    font = QFont("Microsoft YaHei UI")
    font.setPixelSize(int(size * 0.44))
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, initial_of(company))
    painter.end()
    return pixmap


def app_icon_pixmap(size: int = 256) -> QPixmap:
    pixmap = _pixmap(size, ratio=1.0)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    gradient = QLinearGradient(0, 0, size, size)
    gradient.setColorAt(0.0, QColor("#5B9BD5"))
    gradient.setColorAt(1.0, QColor("#2E6FA8"))
    painter.setBrush(QBrush(gradient))
    painter.setPen(Qt.NoPen)
    painter.drawRoundedRect(QRectF(0, 0, size, size), size * 0.22, size * 0.22)

    painter.setBrush(QColor("#FFFFFF"))
    card = QRectF(size * 0.2, size * 0.24, size * 0.6, size * 0.52)
    painter.drawRoundedRect(card, size * 0.06, size * 0.06)

    pen = QPen(QColor("#2E6FA8"))
    pen.setWidthF(size * 0.045)
    pen.setCapStyle(Qt.RoundCap)
    painter.setPen(pen)
    for index, width in enumerate((0.42, 0.3, 0.38)):
        y = size * (0.38 + index * 0.12)
        painter.drawLine(QPointF(size * 0.29, y), QPointF(size * (0.29 + width), y))

    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#3FA97A"))
    painter.drawEllipse(QRectF(size * 0.61, size * 0.55, size * 0.14, size * 0.14))
    painter.end()
    return pixmap


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(app_icon_pixmap(size))
    return icon


def tray_icon() -> QIcon:
    return app_icon()


def _glyph_pixmap(text: str, color: str, size: int = 16, bold: bool = False) -> QPixmap:
    pixmap = _pixmap(size)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(QColor(color))
    font = QFont("Segoe UI")
    font.setPixelSize(int(size * 0.78))
    font.setBold(bold)
    painter.setFont(font)
    painter.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, text)
    painter.end()
    return pixmap


def glyph_icon(text: str, color: str, size: int = 16, bold: bool = False) -> QIcon:
    return QIcon(_glyph_pixmap(text, color, size, bold))


def pin_icon(active: bool, size: int = 16) -> QIcon:
    color = theme.ACCENT if active else theme.SUBTEXT
    pixmap = _pixmap(size)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(color))
    pen.setWidthF(1.6)
    pen.setCapStyle(Qt.RoundCap)
    painter.setPen(pen)
    painter.setBrush(QColor(color) if active else Qt.NoBrush)
    path = QPainterPath()
    path.moveTo(size * 0.32, size * 0.18)
    path.lineTo(size * 0.68, size * 0.18)
    path.lineTo(size * 0.58, size * 0.46)
    path.lineTo(size * 0.72, size * 0.56)
    path.lineTo(size * 0.28, size * 0.56)
    path.lineTo(size * 0.42, size * 0.46)
    path.closeSubpath()
    painter.drawPath(path)
    painter.drawLine(QPointF(size * 0.5, size * 0.56), QPointF(size * 0.5, size * 0.82))
    painter.end()
    return QIcon(pixmap)


def link_badge_pixmap(color: str = "#9AA1AA", size: int = 12) -> QPixmap:
    pixmap = _pixmap(size)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(color))
    pen.setWidthF(1.4)
    pen.setCapStyle(Qt.RoundCap)
    painter.setPen(pen)
    painter.drawLine(QPointF(size * 0.38, size * 0.62), QPointF(size * 0.62, size * 0.38))
    painter.drawLine(QPointF(size * 0.34, size * 0.5), QPointF(size * 0.2, size * 0.64))
    painter.drawLine(QPointF(size * 0.5, size * 0.34), QPointF(size * 0.64, size * 0.2))
    painter.end()
    return pixmap


def dot_pixmap(color: str, size: int = 8) -> QPixmap:
    pixmap = _pixmap(size)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(color))
    painter.drawEllipse(QRectF(0, 0, size, size))
    painter.end()
    return pixmap
