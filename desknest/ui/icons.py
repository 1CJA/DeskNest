from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_SVG_PATHS: dict[str, str] = {
    "grid": (
        '<rect x="3" y="3" width="7" height="7" rx="2"/>'
        '<rect x="14" y="3" width="7" height="7" rx="2"/>'
        '<rect x="3" y="14" width="7" height="7" rx="2"/>'
        '<rect x="14" y="14" width="7" height="7" rx="2"/>'
    ),
    "star": (
        '<path d="M12 3.2l2.62 5.31 5.86.85-4.24 4.13 1 5.84L12 16.57l-5.24 2.76 '
        '1-5.84-4.24-4.13 5.86-.85L12 3.2z"/>'
    ),
    "star_filled": (
        '<path fill="currentColor" stroke="none" d="M12 3.2l2.62 5.31 5.86.85-4.24 '
        '4.13 1 5.84L12 16.57l-5.24 2.76 1-5.84-4.24-4.13 5.86-.85L12 3.2z"/>'
    ),
    "heart": (
        '<path d="M12 20.3s-7.2-4.55-9-8.85C1.65 8.2 3.65 4.8 7.2 4.8c2.05 0 3.7 1.1 '
        '4.8 2.65C13.1 5.9 14.75 4.8 16.8 4.8c3.55 0 5.55 3.4 4.2 6.65-1.8 4.3-9 '
        '8.85-9 8.85z"/>'
    ),
    "briefcase": (
        '<rect x="3" y="7" width="18" height="13" rx="2.5"/>'
        '<path d="M8.5 7V5.5A2 2 0 0 1 10.5 3.5h3a2 2 0 0 1 2 2V7"/>'
        '<path d="M3 12.5h18"/>'
    ),
    "gamepad": (
        '<rect x="2.5" y="7" width="19" height="10.5" rx="5.25"/>'
        '<path d="M8 10.5v3.5M6.25 12.25h3.5"/>'
        '<circle cx="15.5" cy="11.2" r="0.8" fill="currentColor" stroke="none"/>'
        '<circle cx="17.8" cy="13.2" r="0.8" fill="currentColor" stroke="none"/>'
    ),
    "palette": (
        '<path d="M12 3.2a8.8 8.8 0 0 0 0 17.6c1.1 0 1.85-.82 1.85-1.75 0-.5-.2-.96-.52-1.32'
        '-.32-.37-.52-.83-.52-1.34 0-1 .82-1.8 1.84-1.8h2.05a4.1 4.1 0 0 0 4.1-4.1'
        'C20.8 6.4 16.86 3.2 12 3.2z"/>'
        '<circle cx="8" cy="11" r="1.1" fill="currentColor" stroke="none"/>'
        '<circle cx="10.5" cy="7.5" r="1.1" fill="currentColor" stroke="none"/>'
        '<circle cx="14.8" cy="7.8" r="1.1" fill="currentColor" stroke="none"/>'
    ),
    "terminal": (
        '<rect x="3" y="4.5" width="18" height="15" rx="3"/>'
        '<path d="M7.5 9.5l3 2.5-3 2.5M12.5 14.5h4"/>'
    ),
    "wrench": (
        '<path d="M14.7 6.3a4.6 4.6 0 0 0-5.95 5.95L4.1 16.9a1.85 1.85 0 0 0 2.6 '
        '2.6l4.65-4.65a4.6 4.6 0 0 0 5.95-5.95l-2.6 2.6-2.6-2.6 2.6-2.6z"/>'
    ),
    "folder": (
        '<path d="M3 7a2.5 2.5 0 0 1 2.5-2.5h4l2 2.2h7A2.5 2.5 0 0 1 21 9.2v8.3'
        'A2.5 2.5 0 0 1 18.5 20h-13A2.5 2.5 0 0 1 3 17.5V7z"/>'
    ),
    "search": (
        '<circle cx="10.8" cy="10.8" r="6.3"/>'
        '<path d="M15.6 15.6L20 20"/>'
    ),
    "scan": (
        '<path d="M4 8.5V6a2 2 0 0 1 2-2h2.5M15.5 4H18a2 2 0 0 1 2 2v2.5'
        'M20 15.5V18a2 2 0 0 1-2 2h-2.5M8.5 20H6a2 2 0 0 1-2-2v-2.5"/>'
        '<circle cx="12" cy="12" r="2.6"/>'
    ),
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "more": (
        '<circle cx="6" cy="12" r="1.45" fill="currentColor" stroke="none"/>'
        '<circle cx="12" cy="12" r="1.45" fill="currentColor" stroke="none"/>'
        '<circle cx="18" cy="12" r="1.45" fill="currentColor" stroke="none"/>'
    ),
    "settings": (
        '<circle cx="12" cy="12" r="3"/>'
        '<path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83'
        'l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0'
        'v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83'
        'l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09'
        'a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83'
        'l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09'
        'a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83'
        'l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 0 1 0 4h-.09'
        'a1.65 1.65 0 0 0-1.51 1z"/>'
    ),
    "moon": (
        '<path d="M20.2 14.3A8.3 8.3 0 0 1 9.7 3.8a8.5 8.5 0 1 0 10.5 10.5z"/>'
    ),
    "sun": (
        '<circle cx="12" cy="12" r="4"/>'
        '<path d="M12 2.8v2M12 19.2v2M4.8 4.8l1.4 1.4M17.8 17.8l1.4 1.4'
        'M2.8 12h2M19.2 12h2M4.8 19.2l1.4-1.4M17.8 6.2l1.4-1.4"/>'
    ),
    "archive": (
        '<rect x="3" y="4.5" width="18" height="4" rx="1.2"/>'
        '<path d="M5 8.5v9.5a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8.5M10 13h4"/>'
    ),
    "pin_filled": (
        '<path fill="currentColor" stroke="none" d="M16.2 3.5a1 1 0 0 1 1.4 0l2.9 2.9'
        'a1 1 0 0 1 0 1.4l-1.3 1.3-1.1-.3-3.2 3.2.4 3.4a.8.8 0 0 1-1.36.66l-2.6-2.6'
        '-4.9 4.9a.75.75 0 0 1-1.06-1.06l4.9-4.9-2.6-2.6a.8.8 0 0 1 .66-1.36l3.4.4'
        ' 3.2-3.2-.3-1.1 1.3-1.3z"/>'
    ),
    "undo": (
        '<path d="M4.5 9h10a5 5 0 1 1 0 10H10"/>'
        '<path d="M8.5 5l-4 4 4 4"/>'
    ),
    "upload_drop": (
        '<path d="M12 16V5M7.5 9.5L12 5l4.5 4.5"/>'
        '<path d="M4 16v2.2A2.3 2.3 0 0 0 6.3 20.5h11.4a2.3 2.3 0 0 0 2.3-2.3V16"/>'
    ),
    "tag": (
        '<path d="M3.5 12.2V5.5a2 2 0 0 1 2-2h6.7a2 2 0 0 1 1.4.6l6.8 6.8a2 2 0 0 1 0 2.8'
        'l-6.7 6.7a2 2 0 0 1-2.8 0l-6.8-6.8a2 2 0 0 1-.6-1.4z"/>'
        '<circle cx="8.2" cy="8.2" r="1.2" fill="currentColor" stroke="none"/>'
    ),
    "win_min": '<path d="M5 12h14"/>',
    "win_max": '<rect x="5.5" y="5.5" width="13" height="13" rx="1"/>',
    "win_close": '<path d="M6 6l12 12M18 6L6 18"/>',
}


def category_icon_name(name: str) -> str:
    """Pick a fitting thin-line icon for common Chinese/English category names."""
    text = name.strip().casefold()
    mapping = (
        (("常用", "fav", "common", "home"), "heart"),
        (("办公", "工作", "office", "work"), "briefcase"),
        (("游戏", "娱乐", "game", "play"), "gamepad"),
        (("设计", "美术", "创意", "design", "art"), "palette"),
        (("开发", "代码", "编程", "dev", "code"), "terminal"),
        (("工具", "系统", "tool", "util"), "wrench"),
        (("文件", "文档", "资料", "file", "doc"), "folder"),
    )
    for keywords, icon_name in mapping:
        if any(k in text for k in keywords):
            return icon_name
    return "tag"


def svg_pixmap(name: str, color: str, size: int = 18, stroke_width: float = 1.75) -> QPixmap:
    body = _SVG_PATHS.get(name, _SVG_PATHS["tag"]).replace("currentColor", color)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="{stroke_width}" '
        f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    )
    dpr = 2
    px = size * dpr
    pixmap = QPixmap(px, px)
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, px, px))
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


def svg_icon(name: str, color: str, size: int = 18, stroke_width: float = 1.75) -> QIcon:
    return QIcon(svg_pixmap(name, color, size=size, stroke_width=stroke_width))


def app_logo_pixmap(size: int = 28) -> QPixmap:
    """Minimal flat layered-card DeskNest brand mark."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">'
        '<rect x="4" y="4" width="120" height="120" rx="28" fill="#18181B"/>'
        '<rect x="28" y="30" width="72" height="16" rx="8" fill="#52525B"/>'
        '<rect x="28" y="56" width="72" height="16" rx="8" fill="#A1A1AA"/>'
        '<rect x="28" y="82" width="72" height="16" rx="8" fill="#FAFAFA"/>'
        '</svg>'
    )
    dpr = 2
    px = size * dpr
    pixmap = QPixmap(px, px)
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, px, px))
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


def app_icon() -> QIcon:
    """Multi-resolution QIcon for window, taskbar, and system tray."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">'
        '<rect x="4" y="4" width="120" height="120" rx="28" fill="#18181B"/>'
        '<rect x="28" y="30" width="72" height="16" rx="8" fill="#52525B"/>'
        '<rect x="28" y="56" width="72" height="16" rx="8" fill="#A1A1AA"/>'
        '<rect x="28" y="82" width="72" height="16" rx="8" fill="#FAFAFA"/>'
        '</svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter, QRectF(0, 0, size, size))
        painter.end()
        icon.addPixmap(pm)
    return icon
