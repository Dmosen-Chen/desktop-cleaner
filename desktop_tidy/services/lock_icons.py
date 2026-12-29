"""Shared painted lock icons for panel and Home layout controls."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

_CACHE: dict[tuple[bool, int], QIcon] = {}


def lock_icon(*, locked: bool, size: int = 16) -> QIcon:
    key = (bool(locked), int(size))
    cached = _CACHE.get(key)
    if cached is not None:
        return cached

    scale = max(1, int(size)) / 16.0
    pixmap = QPixmap(max(1, int(size)), max(1, int(size)))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(QColor(255, 255, 255))
    pen.setWidthF(1.5 * scale)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    body_left = 4.5 * scale
    body_right = 11.5 * scale
    body_top = 8.5 * scale
    body_bottom = 14.0 * scale
    body = QPainterPath()
    body.addRoundedRect(
        QRectF(
            body_left,
            body_top,
            body_right - body_left,
            body_bottom - body_top,
        ),
        1.4 * scale,
        1.4 * scale,
    )
    painter.drawPath(body)

    shackle_left = body_left + 1.0 * scale
    shackle_right = body_right - 1.0 * scale
    shackle_top = 3.0 * scale
    shackle_rect = QRectF(
        shackle_left - 0.5 * scale,
        shackle_top,
        shackle_right - shackle_left + 1.0 * scale,
        body_top - shackle_top + 0.5 * scale,
    )
    shackle = QPainterPath()
    shackle.moveTo(shackle_left, body_top)
    if locked:
        shackle.arcTo(shackle_rect, 180.0, -180.0)
        shackle.lineTo(shackle_right, body_top)
    else:
        shackle.arcTo(shackle_rect, 180.0, -135.0)
    painter.drawPath(shackle)
    painter.end()

    icon = QIcon(pixmap)
    _CACHE[key] = icon
    return icon
