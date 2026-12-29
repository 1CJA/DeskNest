from __future__ import annotations

import time

from PySide6.QtCore import (
    QMimeData,
    QPoint,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QDrag,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMenu,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QWidget,
)

from desknest.ui.icons import svg_pixmap

ITEM_MIME = "application/x-desknest-item"
CATEGORY_MIME = "application/x-desknest-category"
ROLE = Qt.ItemDataRole.UserRole
META_ROLE = ROLE + 1       # (is_pinned, is_favorite, kind_label)
COUNT_ROLE = ROLE + 2      # category item count (int)
ICON_NAME_ROLE = ROLE + 3  # sidebar svg icon name (str)

FAVORITES_ID = -1


def _apply_glass_menu_flags(menu: QMenu) -> QMenu:
    menu.setWindowFlags(
        Qt.WindowType.Popup
        | Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.NoDropShadowWindowHint
    )
    menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    return menu


class _GlassMenu(QMenu):
    """QMenu whose submenus also inherit frameless translucent rounded corners."""

    def addMenu(self, *args):
        submenu = super().addMenu(*args)
        if isinstance(submenu, QMenu):
            _apply_glass_menu_flags(submenu)
        return submenu


def make_glass_menu(parent=None) -> QMenu:
    """Create a true rounded translucent QMenu with no square OS backdrop corners."""
    return _apply_glass_menu_flags(_GlassMenu(parent))


def _sidebar_more_rect(item_rect: QRect) -> QRectF:
    rect = QRectF(item_rect).adjusted(2, 2, -2, -2)
    return QRectF(rect.right() - 26, rect.center().y() - 10, 20, 20)


def accept_local_files(event):
    """Accept references as Copy, so Explorer must never remove the originals."""
    mime = event.mimeData()
    urls = mime.urls()
    if (
        mime.hasFormat(ITEM_MIME)
        or mime.hasFormat(CATEGORY_MIME)
        or not urls
        or not all(url.isLocalFile() for url in urls)
        or not event.possibleActions() & Qt.DropAction.CopyAction
    ):
        event.ignore()
        return []
    paths = [url.toLocalFile() for url in urls]
    if not all(paths):
        event.ignore()
        return []
    event.setDropAction(Qt.DropAction.CopyAction)
    event.accept()
    return paths


class TrafficLights(QWidget):
    """Minimal macOS-inspired window control dots."""

    closeClicked = Signal()
    minimizeClicked = Signal()
    maximizeClicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hover = False
        self.setFixedSize(62, 20)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _dot_rects(self):
        return [
            ("close", QRectF(4, 4, 12, 12), QColor("#FF5F57"), QColor("#E0443E")),
            ("min", QRectF(24, 4, 12, 12), QColor("#FEBC2E"), QColor("#DEA123")),
            ("max", QRectF(44, 4, 12, 12), QColor("#28C840"), QColor("#1AAB29")),
        ]

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            for kind, rect, _, _ in self._dot_rects():
                if rect.adjusted(-3, -3, 3, 3).contains(pos):
                    if kind == "close":
                        self.closeClicked.emit()
                    elif kind == "min":
                        self.minimizeClicked.emit()
                    else:
                        self.maximizeClicked.emit()
                    event.accept()
                    return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for kind, rect, fill, border in self._dot_rects():
            painter.setBrush(fill)
            painter.setPen(QPen(border, 0.8))
            painter.drawEllipse(rect)
            if self._hover:
                pen = QPen(QColor(0, 0, 0, 150), 1.3)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)
                cx, cy = rect.center().x(), rect.center().y()
                if kind == "close":
                    painter.drawLine(QPoint(int(cx - 2.5), int(cy - 2.5)), QPoint(int(cx + 2.5), int(cy + 2.5)))
                    painter.drawLine(QPoint(int(cx + 2.5), int(cy - 2.5)), QPoint(int(cx - 2.5), int(cy + 2.5)))
                elif kind == "min":
                    painter.drawLine(QPoint(int(cx - 3), int(cy)), QPoint(int(cx + 3), int(cy)))
                else:
                    painter.drawLine(QPoint(int(cx - 2.5), int(cy)), QPoint(int(cx + 2.5), int(cy)))
                    painter.drawLine(QPoint(int(cx), int(cy - 2.5)), QPoint(int(cx), int(cy + 2.5)))
        painter.end()


class SegmentedFilter(QFrame):
    """Apple-style translucent segmented control for item types."""

    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self.setObjectName("segment_bar")
        self.setFixedHeight(32)
        layout = QHBoxLayout(self)
        # Keep 3px top/bottom/left/right symmetry inside the 1px bordered 32px frame.
        layout.setContentsMargins(3, 0, 3, 0)
        layout.setSpacing(2)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}
        for index, (key, label) in enumerate(options):
            btn = QPushButton(label)
            btn.setObjectName("segment_btn")
            btn.setFixedHeight(24)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if index == 0:
                btn.setChecked(True)
            self._group.addButton(btn)
            self._buttons[key] = btn
            btn.clicked.connect(lambda checked=False, k=key: self.changed.emit(k))
            layout.addWidget(btn, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_current(self, key: str):
        btn = self._buttons.get(key)
        if btn:
            btn.setChecked(True)


class FileDropLabel(QLabel):
    filesDropped = Signal(list)

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setAcceptDrops(True)
        self._drag_over = False
        self._dark = False

    def set_dark(self, dark: bool):
        self._dark = dark
        self.update()

    def dragEnterEvent(self, event):
        paths = accept_local_files(event)
        if paths:
            self._drag_over = True
            self.update()

    def dragMoveEvent(self, event):
        accept_local_files(event)

    def dragLeaveEvent(self, event):
        self._drag_over = False
        self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._drag_over = False
        self.update()
        paths = accept_local_files(event)
        if paths:
            self.filesDropped.emit(paths)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box_w = min(self.width() - 48, 420)
        box_h = min(self.height() - 48, 220)
        rect = QRectF(
            (self.width() - box_w) / 2,
            (self.height() - box_h) / 2,
            box_w,
            box_h,
        )
        if self._drag_over:
            fill = QColor(0, 122, 255, 28) if self._dark else QColor(0, 122, 255, 18)
            stroke = QColor(80, 165, 255, 200) if self._dark else QColor(0, 122, 255, 170)
        else:
            fill = QColor(255, 255, 255, 10) if self._dark else QColor(255, 255, 255, 95)
            stroke = QColor(255, 255, 255, 42) if self._dark else QColor(20, 28, 45, 34)
        pen = QPen(stroke, 1.4, Qt.PenStyle.DashLine)
        painter.setBrush(fill)
        painter.setPen(pen)
        painter.drawRoundedRect(rect, 22, 22)

        icon_color = "#7CB3FF" if self._drag_over else ("#9AA3B5" if self._dark else "#7D8594")
        pm = svg_pixmap("upload_drop", icon_color, size=34, stroke_width=1.6)
        painter.drawPixmap(int(rect.center().x() - 17), int(rect.top() + 44), pm)

        text_rect = rect.adjusted(28, 92, -28, -28)
        painter.setPen(QColor("#D0D6E2" if self._dark else "#5C6370"))
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, self.text())
        painter.end()


class SidebarDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(option.rect.width(), 34)

    def paint(self, painter, option, index):
        widget = self.parent()
        dark = bool(widget.property("dark"))
        hovered_row = widget.property("hover_row")
        drop_row = widget.property("drop_row")
        menu_row = widget.property("menu_row")
        row = index.row()
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        is_drop = drop_row == row
        is_hover = hovered_row == row or menu_row == row

        rect = QRectF(option.rect).adjusted(2, 2, -2, -2)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        if is_drop:
            painter.setBrush(QColor(0, 122, 255, 42 if dark else 26))
            painter.setPen(QPen(QColor(0, 122, 255, 190), 1.4))
            painter.drawRoundedRect(rect, 10, 10)
        elif selected:
            fill = QColor(255, 255, 255, 32) if dark else QColor(255, 255, 255, 210)
            border = QColor(255, 255, 255, 38) if dark else QColor(20, 28, 45, 14)
            painter.setBrush(fill)
            painter.setPen(QPen(border, 0.8))
            painter.drawRoundedRect(rect, 10, 10)
        elif is_hover:
            painter.setBrush(QColor(255, 255, 255, 15) if dark else QColor(20, 28, 45, 10))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(rect, 10, 10)

        if selected:
            text_color = QColor("#FFFFFF" if dark else "#1D1D1F")
        else:
            text_color = QColor("#D5DBE6" if dark else "#2C3038")

        font = QFont(option.font)
        font.setWeight(QFont.Weight.DemiBold if selected else QFont.Weight.Normal)
        font.setPointSize(10)
        painter.setFont(font)
        painter.setPen(text_color)
        text_rect = rect.adjusted(12, 0, -34, 0)
        label = painter.fontMetrics().elidedText(index.data() or "", Qt.TextElideMode.ElideRight, int(text_rect.width()))
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)

        cat_id = int(index.data(ROLE) or 0)
        if is_hover and cat_id > 0:
            mrect = _sidebar_more_rect(option.rect)
            painter.setBrush(QColor(255, 255, 255, 24 if dark else 140))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(mrect)
            pm = svg_pixmap("more", "#E6EBF5" if dark else "#3C4250", size=13)
            painter.drawPixmap(int(mrect.center().x() - 6.5), int(mrect.center().y() - 6.5), pm)

        painter.restore()


class CategoryListWidget(QListWidget):
    itemDropped = Signal(int, int)
    categoryDropped = Signal(int, int)
    filesDropped = Signal(list, int)
    menuRequested = Signal(int, QPoint)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("categories")
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QListWidget.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setMouseTracking(True)
        self.setProperty("hover_row", -1)
        self.setProperty("drop_row", -1)
        self.setProperty("menu_row", -1)
        self.setProperty("dark", False)
        self._last_menu_close_time = 0.0
        self._menu_open = False
        self.setItemDelegate(SidebarDelegate(self))
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

    def set_dark(self, dark: bool):
        self.setProperty("dark", dark)
        self.viewport().update()

    def set_menu_state(self, row: int, is_open: bool):
        self._menu_open = is_open
        self.setProperty("menu_row", row if is_open else -1)
        if not is_open:
            self._last_menu_close_time = time.monotonic()
            self.setProperty("hover_row", -1)
        self.viewport().update()

    def mouseMoveEvent(self, event):
        if self._menu_open:
            return
        item = self.itemAt(event.position().toPoint())
        row = self.row(item) if item else -1
        if row != self.property("hover_row"):
            self.setProperty("hover_row", row)
            self.viewport().update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if not self._menu_open:
            self.setProperty("hover_row", -1)
            self.viewport().update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if self._menu_open:
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            item = self.itemAt(pos)
            if item and int(item.data(ROLE) or 0) > 0:
                vr = self.visualItemRect(item)
                mrect = _sidebar_more_rect(vr)
                if mrect.adjusted(-2, -2, 2, 2).contains(pos):
                    event.accept()
                    # Ignore clicks that arrive immediately after dismissing the popup (Qt replay quirk).
                    if time.monotonic() - self._last_menu_close_time < 0.25:
                        return
                    cat_id = int(item.data(ROLE))
                    row_idx = self.row(item)
                    self.setCurrentRow(row_idx)
                    global_pos = self.viewport().mapToGlobal(QPoint(int(vr.right()) + 8, int(vr.top())))
                    self.set_menu_state(row_idx, True)
                    QTimer.singleShot(0, lambda cid=cat_id, gp=global_pos: self.menuRequested.emit(cid, gp))
                    return
        super().mousePressEvent(event)

    def startDrag(self, supportedActions):
        items = self.selectedItems()
        if not items:
            return
        mime = self.mimeData(items)
        if mime is None:
            return
        drag = QDrag(self)
        drag.setMimeData(mime)
        icon = items[0].icon()
        if not icon.isNull():
            pm = icon.pixmap(self._icon_px, self._icon_px)
            if not pm.isNull():
                drag.setPixmap(pm)
                drag.setHotSpot(QPoint(pm.width() // 2, pm.height() // 2))
        # Do NOT delegate to super().startDrag() — Qt removes the row from QListWidget
        # on MoveAction before our deferred reorder callback runs, making icons vanish.
        drag.exec(Qt.DropAction.MoveAction)

    def mimeData(self, items):
        mime = QMimeData()
        if items and int(items[0].data(ROLE) or 0) > 0:
            mime.setData(CATEGORY_MIME, str(items[0].data(ROLE)).encode())
        return mime

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(ITEM_MIME) or event.mimeData().hasFormat(CATEGORY_MIME):
            event.acceptProposedAction()
        else:
            accept_local_files(event)

    def dragMoveEvent(self, event):
        target = self.itemAt(event.position().toPoint())
        drop_row = self.row(target) if target else -1
        if not target:
            event.ignore()
            drop_row = -1
        elif not (event.mimeData().hasFormat(ITEM_MIME) or event.mimeData().hasFormat(CATEGORY_MIME)):
            if not accept_local_files(event):
                drop_row = -1
        elif int(target.data(ROLE) or 0) > 0:
            event.acceptProposedAction()
        else:
            event.ignore()
            drop_row = -1
        if drop_row != self.property("drop_row"):
            self.setProperty("drop_row", drop_row)
            self.viewport().update()

    def dragLeaveEvent(self, event):
        self.setProperty("drop_row", -1)
        self.viewport().update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self.setProperty("drop_row", -1)
        self.viewport().update()
        target = self.itemAt(event.position().toPoint())
        if not target:
            event.ignore()
            return
        mime = event.mimeData()
        target_id = int(target.data(ROLE) or 0)
        if not (mime.hasFormat(ITEM_MIME) or mime.hasFormat(CATEGORY_MIME)):
            paths = accept_local_files(event)
            if paths:
                self.filesDropped.emit(paths, max(0, target_id))
            return
        if target_id <= 0:
            event.ignore()
            return
        try:
            if mime.hasFormat(ITEM_MIME):
                self.itemDropped.emit(int(bytes(mime.data(ITEM_MIME))), target_id)
            elif mime.hasFormat(CATEGORY_MIME):
                self.categoryDropped.emit(int(bytes(mime.data(CATEGORY_MIME))), target_id)
            else:
                event.ignore()
                return
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        except ValueError:
            event.ignore()


def _card_tile_rect(item_rect: QRect, icon_px: int) -> QRectF:
    base_tile_w = max(108, icon_px + 64)
    tile = QRectF(item_rect).adjusted(4, 4, -4, -4)
    if tile.width() > base_tile_w:
        dx = (tile.width() - base_tile_w) / 2
        tile = tile.adjusted(dx, 0, -dx, 0)
    return tile


def _card_plate_rect(item_rect: QRect, icon_px: int, active: bool = False) -> QRectF:
    tile = _card_tile_rect(item_rect, icon_px)
    plate_size = icon_px + 20
    rect = QRectF(
        tile.center().x() - plate_size / 2,
        tile.top() + 18,
        plate_size,
        plate_size,
    )
    if active:
        rect = rect.adjusted(-2.5, -2.5, 2.5, 2.5)
    return rect


def _more_button_rect(item_rect: QRect, icon_px: int = 48) -> QRectF:
    plate = _card_plate_rect(item_rect, icon_px, active=True)
    return QRectF(plate.right() - 12, plate.top() - 7, 21, 21)


def _card_hit_rect(item_rect: QRect, icon_px: int = 48) -> QRectF:
    """Tight interactive bounds covering only the icon plate, label, and corner menu button."""
    plate = _card_plate_rect(item_rect, icon_px, active=False)
    mrect = _more_button_rect(item_rect, icon_px)
    left = plate.left() - 4
    right = max(plate.right() + 4, mrect.right() + 3)
    top = min(plate.top() - 3, mrect.top() - 3)
    bottom = plate.bottom() + 28
    return QRectF(left, top, right - left, bottom - top)


class CardDelegate(QStyledItemDelegate):
    """Borderless macOS Launchpad-style floating icon delegate (Scheme A)."""

    def sizeHint(self, option, index):
        return self.parent().gridSize()

    def paint(self, painter, option, index):
        grid = self.parent()
        dark = bool(grid.property("dark"))
        hovered_row = grid.property("hover_row")
        # Rely strictly on ItemGrid's tight hit-tested hover_row (not Qt's full-cell State_MouseOver).
        is_hover = hovered_row == index.row()
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        active = is_hover or selected

        icon_px = grid.iconSize().width()
        tile = _card_tile_rect(option.rect, icon_px)
        base_plate = _card_plate_rect(option.rect, icon_px, active=False)
        plate_rect = _card_plate_rect(option.rect, icon_px, active=active)
        plate_size = plate_rect.width()
        corner_r = plate_size * 0.24

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        meta = index.data(META_ROLE)
        pinned, favorite = (bool(meta[0]), bool(meta[1])) if meta else (False, False)

        # Smooth Gaussian-like ambient glow:
        # - hover (light): neutral soft slate shadow (never conflicts with pinned blue)
        # - hover (dark): soft white glow
        # - pinned: soft blue glow
        # - favorite: soft warm amber glow
        # - selected: distinct crisp blue border + subtle blue tint
        glow_rgb: tuple[int, int, int] | None = None
        peak_alpha = 0
        max_expand = 8.0
        border_override: QColor | None = None
        bg_override: QColor | None = None
        border_width = 1.1 if active else 0.8

        if active:
            if is_hover and not selected:
                if pinned:
                    glow_rgb = (96, 165, 250)
                    peak_alpha = 32
                    max_expand = 10.5
                    border_override = QColor(96, 165, 250, 185)
                elif favorite:
                    glow_rgb = (251, 191, 36)
                    peak_alpha = 30
                    max_expand = 10.5
                    border_override = QColor(251, 191, 36, 180)
                elif dark:
                    glow_rgb = (255, 255, 255)
                    peak_alpha = 26
                    max_expand = 10.5
                else:
                    # Neutral soft slate elevation on light theme (zero blue clash with pinned).
                    glow_rgb = (30, 41, 59)
                    peak_alpha = 18
                    max_expand = 9.5
                    border_override = QColor(30, 41, 59, 44)
            else:
                # Selected (marquee / Ctrl+A / Ctrl+Click): crisp blue border + faint blue fill.
                glow_rgb = (59, 130, 246)
                peak_alpha = 24 if is_hover else 18
                max_expand = 9.5
                border_override = QColor(59, 130, 246, 225 if is_hover else 205) if not dark else QColor(96, 165, 250, 225 if is_hover else 200)
                bg_override = QColor(59, 130, 246, 30 if is_hover else 24) if not dark else QColor(96, 165, 250, 56 if is_hover else 44)
                border_width = 1.5
        elif pinned:
            glow_rgb = (96, 165, 250)
            peak_alpha = 20
            max_expand = 7.5
            border_override = QColor(96, 165, 250, 118 if dark else 145)
        elif favorite:
            glow_rgb = (251, 191, 36)
            peak_alpha = 18
            max_expand = 7.5
            border_override = QColor(251, 191, 36, 112 if dark else 140)

        if glow_rgb is not None and peak_alpha > 0:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            steps = 14 if active else 10
            for s in range(steps):
                t = s / (steps - 1)
                expand = 0.6 + t * max_expand
                alpha = int(round(peak_alpha * ((1.0 - t) ** 2.1)))
                if alpha <= 0:
                    continue
                r = corner_r + expand * 0.55
                painter.setPen(QPen(QColor(*glow_rgb, alpha), 2.0))
                painter.drawRoundedRect(plate_rect.adjusted(-expand, -expand, expand, expand), r, r)

        # Soft ambient drop shadow beneath the icon plate
        shadow_rect = plate_rect.translated(0, 4 if active else 3)
        painter.setBrush(QColor(0, 0, 0, 56 if (dark and active) else (42 if dark else (28 if active else 16))))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(shadow_rect, corner_r, corner_r)

        if dark:
            plate_bg = bg_override or QColor(255, 255, 255, 58 if active else 20)
            plate_border = border_override or QColor(255, 255, 255, 118 if active else 28)
        else:
            plate_bg = bg_override or QColor(255, 255, 255, 248 if active else 228)
            plate_border = border_override or QColor(255, 255, 255, 255 if active else 245)
        painter.setBrush(plate_bg)
        painter.setPen(QPen(plate_border, border_width if (active or border_override) else 0.8))
        painter.drawRoundedRect(plate_rect, corner_r, corner_r)

        # Draw actual application / file icon centered inside squircle plate
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if icon is not None:
            draw_icon_px = icon_px + (3 if active else 0)
            icon_rect = QRect(
                int(plate_rect.center().x() - draw_icon_px / 2),
                int(plate_rect.center().y() - draw_icon_px / 2),
                draw_icon_px,
                draw_icon_px,
            )
            icon.paint(painter, icon_rect)

        # Hover quick-action '...' bubble tucked cleanly onto plate top-right corner
        if is_hover:
            mrect = _more_button_rect(option.rect, icon_px)
            painter.setBrush(QColor(38, 43, 54, 232) if dark else QColor(255, 255, 255, 240))
            painter.setPen(QPen(QColor(255, 255, 255, 68 if dark else 30), 0.9))
            painter.drawEllipse(mrect)
            pm = svg_pixmap("more", "#F2F4F8" if dark else "#3C4250", size=12)
            painter.drawPixmap(int(mrect.center().x() - 6), int(mrect.center().y() - 6), pm)

        # Clean centered label underneath (bare on frosted canvas!)
        font = QFont(option.font)
        font.setWeight(QFont.Weight.Medium)
        font.setPointSize(9 if icon_px <= 40 else 10)
        painter.setFont(font)
        painter.setPen(QColor("#FFFFFF" if (dark and active) else ("#ECEFF5" if dark else "#24272E")))
        label_rect = QRectF(
            tile.left() + 4,
            base_plate.bottom() + 9,
            tile.width() - 8,
            24,
        )
        text = painter.fontMetrics().elidedText(index.data() or "", Qt.TextElideMode.ElideRight, int(label_rect.width()))
        painter.drawText(label_rect, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, text)

        painter.restore()


class _OverlayScrollBar(QWidget):
    """macOS-style sleek overlay scrollbar: hidden at rest, revealed on scroll or hover."""

    def __init__(self, view: QAbstractItemView):
        super().__init__(view)
        self._view = view
        self._opacity = 0.0
        self._hovered = False
        self._dragging = False
        self._drag_offset = 0
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._fade_out)

        self._fade_timer = QTimer(self)
        self._fade_timer.setInterval(16)
        self._fade_timer.timeout.connect(self._step_fade)
        self._target_opacity = 0.0

        sb = view.verticalScrollBar()
        sb.valueChanged.connect(self._on_scroll)
        sb.rangeChanged.connect(self._sync_geometry)
        self._sync_geometry()

    def _sync_geometry(self):
        bar_w = 14
        rect = self._view.rect()
        self.setGeometry(rect.right() - bar_w + 1, rect.top() + 4, bar_w, max(0, rect.height() - 8))
        self.raise_()
        if self._view.verticalScrollBar().maximum() <= 0:
            self._opacity = 0.0
            self._target_opacity = 0.0
            self._fade_timer.stop()
            self._hide_timer.stop()
        self.update()

    def _on_scroll(self):
        if self._view.verticalScrollBar().maximum() <= 0:
            return
        self._reveal()
        if not self._hovered and not self._dragging:
            self._hide_timer.start(900)

    def _reveal(self):
        self._hide_timer.stop()
        self._target_opacity = 1.0
        self._fade_timer.start()

    def _fade_out(self):
        if self._hovered or self._dragging:
            return
        self._target_opacity = 0.0
        self._fade_timer.start()

    def _step_fade(self):
        diff = self._target_opacity - self._opacity
        if abs(diff) < 0.06:
            self._opacity = self._target_opacity
            self._fade_timer.stop()
        else:
            self._opacity += diff * 0.28
        self.update()

    def _thumb_rect(self) -> QRectF | None:
        sb = self._view.verticalScrollBar()
        maximum = sb.maximum()
        if maximum <= 0:
            return None
        page = sb.pageStep()
        track_h = max(1, self.height() - 8)
        total = maximum + page
        thumb_h = max(32.0, track_h * (page / total))
        frac = sb.value() / maximum
        y = 4.0 + frac * (track_h - thumb_h)
        w = 6.0 if (self._hovered or self._dragging) else 4.5
        x = self.width() - w - 3.0
        return QRectF(x, y, w, thumb_h)

    def enterEvent(self, event):
        if self._view.verticalScrollBar().maximum() > 0:
            self._hovered = True
            self._reveal()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        if not self._dragging:
            self._hide_timer.start(600)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            thumb = self._thumb_rect()
            if thumb is None:
                event.ignore()
                return
            pos = event.position()
            if thumb.adjusted(-4, -4, 4, 4).contains(pos):
                self._dragging = True
                self._drag_offset = pos.y() - thumb.top()
                self._reveal()
            else:
                # Click on track jumps proportionally
                sb = self._view.verticalScrollBar()
                track_h = max(1.0, self.height() - 8.0 - thumb.height())
                frac = max(0.0, min(1.0, (pos.y() - 4.0 - thumb.height() / 2.0) / track_h))
                sb.setValue(int(round(frac * sb.maximum())))
                self._reveal()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging:
            thumb = self._thumb_rect()
            if thumb is not None:
                sb = self._view.verticalScrollBar()
                track_h = max(1.0, self.height() - 8.0 - thumb.height())
                frac = max(0.0, min(1.0, (event.position().y() - self._drag_offset - 4.0) / track_h))
                sb.setValue(int(round(frac * sb.maximum())))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            if not self._hovered:
                self._hide_timer.start(700)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        QApplication.sendEvent(self._view.viewport(), event)
        if self._view.verticalScrollBar().maximum() > 0:
            self._reveal()
            if not self._hovered and not self._dragging:
                self._hide_timer.start(900)

    def paintEvent(self, event):
        if self._opacity <= 0.01:
            return
        thumb = self._thumb_rect()
        if thumb is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        dark = bool(self._view.property("dark"))
        base_alpha = 135 if (self._hovered or self._dragging) else 95
        alpha = int(round(base_alpha * self._opacity))
        color = QColor(255, 255, 255, alpha) if dark else QColor(0, 0, 0, alpha)
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(thumb, thumb.width() / 2.0, thumb.width() / 2.0)


class ItemGrid(QListWidget):
    reorderRequested = Signal(int, int)
    filesDropped = Signal(list)
    menuRequested = Signal(int, QPoint)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("items")
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Snap)
        self.setDragDropMode(QListWidget.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setSpacing(0)
        self.setUniformItemSizes(True)
        self.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.setWordWrap(False)
        self.setMouseTracking(True)
        self.setProperty("hover_row", -1)
        self.setProperty("dark", False)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setItemDelegate(CardDelegate(self))
        self._overlay_sb = _OverlayScrollBar(self)
        self._marquee_origin: QPoint | None = None
        self._marquee_current: QPoint | None = None
        self._marquee_active = False
        self._marquee_base_rows: set[int] = set()
        self._pressed_on_card = False
        self._pressed_row = -1
        self._press_pos: QPoint | None = None
        self._drag_started = False
        self._ignore_next_release = False
        self._modifier_select = False
        self._icon_px = 48
        self.set_icon_size(48)

    def set_icon_size(self, pixels: int):
        self._icon_px = pixels
        self.setIconSize(QSize(pixels, pixels))
        self._update_grid_size()

    def _update_grid_size(self):
        base_w = max(118, self._icon_px + 70)
        cell_h = self._icon_px + 80
        vp_w = self.viewport().width()
        if vp_w > base_w:
            # Reserve scrollbar extent (6px) + small cushion so the last column never wraps.
            avail = max(base_w, vp_w - 10)
            cols = max(1, avail // base_w)
            cell_w = max(base_w, avail // cols)
        else:
            cell_w = base_w
        if self.gridSize() != QSize(cell_w, cell_h):
            self.setGridSize(QSize(cell_w, cell_h))
            self.doItemsLayout()

    def showEvent(self, event):
        super().showEvent(event)
        self._update_grid_size()
        self._overlay_sb._sync_geometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_grid_size()
        self._overlay_sb._sync_geometry()

    def selected_item_ids(self) -> list[int]:
        return [int(it.data(ROLE)) for it in self.selectedItems()]

    def is_on_card(self, pos: QPoint) -> bool:
        item = self.itemAt(pos)
        if not item:
            return False
        rect = self.visualItemRect(item)
        return _card_hit_rect(rect, self._icon_px).contains(pos)

    def _marquee_rect(self) -> QRect:
        if self._marquee_origin is None or self._marquee_current is None:
            return QRect()
        return QRect(self._marquee_origin, self._marquee_current).normalized()

    def mouseMoveEvent(self, event):
        pos = event.position().toPoint()
        if self._marquee_origin is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            if not self._marquee_active and (pos - self._marquee_origin).manhattanLength() > 5:
                self._marquee_active = True
            if self._marquee_active:
                self._marquee_current = pos
                sel_rect = self._marquee_rect()
                for i in range(self.count()):
                    it = self.item(i)
                    hit = _card_hit_rect(self.visualItemRect(it), self._icon_px)
                    it.setSelected((i in self._marquee_base_rows) or hit.intersects(QRectF(sel_rect)))
                self.setProperty("hover_row", -1)
                self.viewport().update()
                event.accept()
                return
        if self._pressed_on_card and (event.buttons() & Qt.MouseButton.LeftButton):
            # Never delegate to QListView.mouseMoveEvent while dragging from a card:
            # QListView can spawn its native square QRubberBand and fight our selection.
            if self._press_pos is not None and not self._drag_started:
                if (pos - self._press_pos).manhattanLength() > QApplication.startDragDistance():
                    self._drag_started = True
                    it = self.item(self._pressed_row) if 0 <= self._pressed_row < self.count() else None
                    if it is not None and not it.isSelected():
                        self.clearSelection()
                        it.setSelected(True)
                        self.setCurrentRow(self._pressed_row)
                    self._pressed_on_card = False
                    self._press_pos = None
                    self._pressed_row = -1
                    if self.dragEnabled():
                        self.startDrag(Qt.DropAction.MoveAction)
                    self._drag_started = False
            event.accept()
            return
        item = self.itemAt(pos)
        row = self.row(item) if (item and self.is_on_card(pos)) else -1
        if row != self.property("hover_row"):
            self.setProperty("hover_row", row)
            self.viewport().update()
        event.accept()

    def leaveEvent(self, event):
        if not self._marquee_active:
            self.setProperty("hover_row", -1)
            self.viewport().update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            mods = event.modifiers()
            self._modifier_select = bool(mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier))
            self._pressed_on_card = False
            self._pressed_row = -1
            self._press_pos = None
            self._drag_started = False
            item = self.itemAt(pos)
            if item:
                rect = self.visualItemRect(item)
                mrect = _more_button_rect(rect, self._icon_px)
                if mrect.adjusted(-4, -4, 4, 4).contains(pos):
                    item_id = int(item.data(ROLE))
                    global_pos = self.viewport().mapToGlobal(pos)
                    event.accept()
                    QTimer.singleShot(0, lambda iid=item_id, gp=global_pos: self.menuRequested.emit(iid, gp))
                    return
                if not _card_hit_rect(rect, self._icon_px).contains(pos):
                    # Clicked blank margin inside the grid cell: start marquee box-selection.
                    self._ignore_next_release = True
                    self._marquee_origin = pos
                    self._marquee_current = pos
                    self._marquee_active = False
                    if mods & Qt.KeyboardModifier.ControlModifier:
                        self._marquee_base_rows = {self.row(it) for it in self.selectedItems()}
                    else:
                        self._marquee_base_rows = set()
                        self.clearSelection()
                        self.setCurrentRow(-1)
                    self.setProperty("hover_row", -1)
                    self.viewport().update()
                    event.accept()
                    return
                # Pressed directly inside a card hit-box: track manually so Qt never spawns QRubberBand.
                row = self.row(item)
                self._pressed_on_card = True
                self._pressed_row = row
                self._press_pos = pos
                self._ignore_next_release = False
                if mods & Qt.KeyboardModifier.ControlModifier:
                    item.setSelected(not item.isSelected())
                    self.setCurrentRow(row)
                elif mods & Qt.KeyboardModifier.ShiftModifier:
                    cur = self.currentRow()
                    if cur < 0:
                        item.setSelected(True)
                    else:
                        lo, hi = min(cur, row), max(cur, row)
                        self.clearSelection()
                        for i in range(lo, hi + 1):
                            self.item(i).setSelected(True)
                    self.setCurrentRow(row)
                else:
                    if not item.isSelected() or len(self.selectedItems()) == 1:
                        self.clearSelection()
                        item.setSelected(True)
                        self.setCurrentRow(row)
                self.viewport().update()
                event.accept()
                return
            else:
                self._ignore_next_release = True
                self._marquee_origin = pos
                self._marquee_current = pos
                self._marquee_active = False
                if mods & Qt.KeyboardModifier.ControlModifier:
                    self._marquee_base_rows = {self.row(it) for it in self.selectedItems()}
                else:
                    self._marquee_base_rows = set()
                    self.clearSelection()
                    self.setCurrentRow(-1)
                self.viewport().update()
                event.accept()
                return
        elif event.button() == Qt.MouseButton.RightButton:
            pos = event.position().toPoint()
            item = self.itemAt(pos)
            if item and self.is_on_card(pos) and item.isSelected() and len(self.selectedItems()) > 1:
                # Preserve multi-selection; Qt emits customContextMenuRequested once on release.
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self._marquee_origin is not None:
                self._marquee_origin = None
                self._marquee_current = None
                self._marquee_active = False
                self._marquee_base_rows = set()
                self._ignore_next_release = False
                self.viewport().update()
                event.accept()
                return
            if self._pressed_on_card:
                row = self._pressed_row
                was_mod = self._modifier_select
                was_drag = self._drag_started
                self._pressed_on_card = False
                self._pressed_row = -1
                self._press_pos = None
                self._drag_started = False
                self._modifier_select = False
                pos = event.position().toPoint()
                it = self.item(row) if 0 <= row < self.count() else None
                if not was_drag and not was_mod and it is not None and self.is_on_card(pos):
                    self.itemClicked.emit(it)
                event.accept()
                return
            pos = event.position().toPoint()
            if getattr(self, "_ignore_next_release", False) or not self.is_on_card(pos):
                self._ignore_next_release = False
                self.clearSelection()
                self.setCurrentRow(-1)
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._marquee_active and self._marquee_origin is not None and self._marquee_current is not None:
            rect = QRectF(self._marquee_rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            painter = QPainter(self.viewport())
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setBrush(QColor(96, 165, 250, 42))
            painter.setPen(QPen(QColor(96, 165, 250, 175), 1.0))
            painter.drawRoundedRect(rect, 8, 8)
            painter.end()

    def startDrag(self, supportedActions):
        items = self.selectedItems()
        if not items:
            return
        mime = self.mimeData(items)
        if mime is None:
            return
        drag = QDrag(self)
        drag.setMimeData(mime)
        icon = items[0].icon()
        if not icon.isNull():
            pm = icon.pixmap(self._icon_px, self._icon_px)
            if not pm.isNull():
                drag.setPixmap(pm)
                drag.setHotSpot(QPoint(pm.width() // 2, pm.height() // 2))
        # Do NOT delegate to super().startDrag() — Qt removes the row from QListWidget
        # on MoveAction before our deferred reorder callback runs, making icons vanish.
        drag.exec(Qt.DropAction.MoveAction)

    def mimeData(self, items):
        mime = QMimeData()
        if items:
            mime.setData(ITEM_MIME, str(items[0].data(ROLE)).encode())
        return mime

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(ITEM_MIME):
            event.acceptProposedAction()
        else:
            accept_local_files(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(ITEM_MIME):
            event.acceptProposedAction()
        else:
            accept_local_files(event)

    def dropEvent(self, event):
        if not event.mimeData().hasFormat(ITEM_MIME):
            paths = accept_local_files(event)
            if paths:
                self.filesDropped.emit(paths)
            return
        try:
            source = int(bytes(event.mimeData().data(ITEM_MIME)))
            target = self.itemAt(event.position().toPoint())
            self.reorderRequested.emit(source, int(target.data(ROLE)) if target else 0)
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        except ValueError:
            event.ignore()


class GlassTooltip(QWidget):
    """Pure rounded translucent tooltip with zero square OS window corners."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._text = ""
        self._dark = True
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._reveal)
        self._pending_anchor: QWidget | None = None
        self.hide()

    def schedule(self, anchor: QWidget, text: str, dark: bool, delay_ms: int = 380):
        self._text = text
        self._dark = dark
        self._pending_anchor = anchor
        self._timer.start(delay_ms)

    def cancel(self):
        self._timer.stop()
        self._pending_anchor = None
        self.hide()

    def _reveal(self):
        anchor = self._pending_anchor
        if anchor is None or not anchor.isVisible() or not self._text:
            return
        fm = self.fontMetrics()
        w = fm.horizontalAdvance(self._text) + 22
        h = 28
        self.setFixedSize(w, h)
        gp = anchor.mapToGlobal(QPoint(anchor.width() // 2, anchor.height()))
        self.move(gp.x() - w // 2, gp.y() + 6)
        self.update()
        self.show()
        self.raise_()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self._dark:
            fill = QColor(34, 38, 48, 240)
            border = QColor(255, 255, 255, 36)
            fg = QColor("#F2F4F8")
        else:
            fill = QColor(252, 253, 255, 246)
            border = QColor(0, 0, 0, 26)
            fg = QColor("#1F2329")
        painter.setBrush(fill)
        painter.setPen(QPen(border, 1.0))
        painter.drawRoundedRect(rect, 9, 9)
        painter.setPen(fg)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._text)


class ToastLabel(QLabel):
    """Subtle floating glass pill notification inside the main window."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text: str, timeout: int = 3800):
        if not text:
            self.hide()
            return
        self.setText(text)
        self.adjustSize()
        self._reposition()
        self.show()
        self.raise_()
        if timeout > 0:
            self._timer.start(timeout)
        else:
            self._timer.stop()

    def _reposition(self):
        parent = self.parentWidget()
        if not parent:
            return
        w = min(self.sizeHint().width() + 12, max(200, parent.width() - 280))
        h = max(32, self.sizeHint().height())
        self.setFixedSize(w, h)
        # Center nicely over the right content area (clearing the 212px sidebar).
        sidebar_offset = 240 if parent.width() > 600 else 0
        content_w = parent.width() - sidebar_offset
        x = sidebar_offset + (content_w - w) // 2
        self.move(max(16, x), parent.height() - h - 22)


class Background(QWidget):
    """Rounded Apple-style frosted glass window canvas."""

    filesDropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self._raw_pixmap = QPixmap()
        self._blurred_pixmap = QPixmap()
        self._blurred_size = QSize()
        self._opacity = 60
        self.dark = False
        self.rounded = True

    def dragEnterEvent(self, event):
        accept_local_files(event)

    def dragMoveEvent(self, event):
        accept_local_files(event)

    def dropEvent(self, event):
        paths = accept_local_files(event)
        if paths:
            self.filesDropped.emit(paths)

    def set_background(self, path: str, dark: bool):
        self._raw_pixmap = QPixmap(path) if path else QPixmap()
        self._blurred_pixmap = QPixmap()
        self._blurred_size = QSize()
        self.dark = dark
        self.update()

    def set_opacity(self, percent: int):
        self._opacity = max(15, min(100, int(percent)))
        self.update()

    def _ensure_blurred(self):
        if self._raw_pixmap.isNull():
            return
        target = self.size()
        if self._blurred_size == target and not self._blurred_pixmap.isNull():
            return
        scaled = self._raw_pixmap.scaled(
            target,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        # Fast, dependency-free frosted blur via downscale + smooth upscale.
        small_w = max(24, target.width() // 26)
        small_h = max(24, target.height() // 26)
        tiny = scaled.scaled(small_w, small_h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self._blurred_pixmap = tiny.scaled(scaled.size(), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self._blurred_size = target

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = 22.0 if self.rounded else 0.0

        clip = QPainterPath()
        clip.addRoundedRect(rect, radius, radius)
        painter.setClipPath(clip)

        alpha_base = int(round(self._opacity * 2.55))
        if not self._raw_pixmap.isNull():
            self._ensure_blurred()
            bx = (self.width() - self._blurred_pixmap.width()) // 2
            by = (self.height() - self._blurred_pixmap.height()) // 2
            painter.drawPixmap(bx, by, self._blurred_pixmap)
            overlay = QColor(18, 22, 32, alpha_base) if self.dark else QColor(246, 248, 252, alpha_base)
            painter.fillRect(self.rect(), overlay)
        else:
            # Translucent frosted glass tint so real Windows DWM blur shines through!
            a1 = max(20, min(255, alpha_base - 4))
            a2 = max(15, min(255, alpha_base - 14))
            a3 = max(25, min(255, alpha_base + 4))
            grad = QLinearGradient(0, 0, self.width(), self.height())
            if self.dark:
                grad.setColorAt(0.0, QColor(24, 32, 50, a1))
                grad.setColorAt(0.5, QColor(18, 23, 35, a2))
                grad.setColorAt(1.0, QColor(26, 31, 46, a3))
            else:
                grad.setColorAt(0.0, QColor(244, 247, 252, a1))
                grad.setColorAt(0.5, QColor(246, 248, 252, a2))
                grad.setColorAt(1.0, QColor(236, 241, 249, a3))
            painter.fillRect(self.rect(), grad)

            # Soft ambient radial glow highlights for subtle depth
            glow1 = QRadialGradient(self.width() * 0.78, self.height() * 0.16, self.width() * 0.52)
            if self.dark:
                glow1.setColorAt(0.0, QColor(72, 128, 220, 34))
                glow1.setColorAt(1.0, QColor(72, 128, 220, 0))
            else:
                glow1.setColorAt(0.0, QColor(168, 210, 255, 48))
                glow1.setColorAt(1.0, QColor(168, 210, 255, 0))
            painter.fillRect(self.rect(), glow1)

            glow2 = QRadialGradient(self.width() * 0.22, self.height() * 0.85, self.width() * 0.45)
            if self.dark:
                glow2.setColorAt(0.0, QColor(96, 108, 190, 26))
                glow2.setColorAt(1.0, QColor(96, 108, 190, 0))
            else:
                glow2.setColorAt(0.0, QColor(218, 228, 255, 52))
                glow2.setColorAt(1.0, QColor(218, 228, 255, 0))
            painter.fillRect(self.rect(), glow2)

        painter.setClipping(False)
        # Subtle luminous inner glass rim
        rim = QColor(255, 255, 255, 42) if self.dark else QColor(255, 255, 255, 220)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(rim, 1.2))
        painter.drawRoundedRect(rect, radius, radius)
        painter.end()
