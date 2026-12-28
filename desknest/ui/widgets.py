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


def _more_button_rect(item_rect: QRect, icon_px: int = 48) -> QRectF:
    tile = _card_tile_rect(item_rect, icon_px)
    return QRectF(tile.right() - 26, tile.top() + 5, 21, 21)


class CardDelegate(QStyledItemDelegate):
    """Borderless macOS Launchpad-style floating icon delegate."""

    def sizeHint(self, option, index):
        return self.parent().gridSize()

    def paint(self, painter, option, index):
        grid = self.parent()
        dark = bool(grid.property("dark"))
        hovered_row = grid.property("hover_row")
        is_hover = hovered_row == index.row() or bool(option.state & QStyle.StateFlag.State_MouseOver)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)

        icon_px = grid.iconSize().width()
        tile = _card_tile_rect(option.rect, icon_px)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        # Hover / selected translucent halo (NO default boxy borders!)
        if is_hover or selected:
            if dark:
                fill = QColor(255, 255, 255, 24 if is_hover else 15)
                border = QColor(255, 255, 255, 42 if is_hover else 24)
            else:
                fill = QColor(255, 255, 255, 195 if is_hover else 130)
                border = QColor(255, 255, 255, 235 if is_hover else 180)
            painter.setBrush(fill)
            painter.setPen(QPen(border, 1.0))
            painter.drawRoundedRect(tile, 20, 20)

        icon_px = grid.iconSize().width()
        # Subtle unified squircle plate behind icon for clean visual rhythm
        plate_size = icon_px + 20
        plate_rect = QRectF(
            tile.center().x() - plate_size / 2,
            tile.top() + 18,
            plate_size,
            plate_size,
        )
        # Soft ambient drop shadow beneath the icon plate
        shadow_rect = plate_rect.translated(0, 3)
        painter.setBrush(QColor(0, 0, 0, 42 if dark else 16))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(shadow_rect, plate_size * 0.24, plate_size * 0.24)

        if dark:
            plate_bg = QColor(255, 255, 255, 20)
            plate_border = QColor(255, 255, 255, 28)
        else:
            plate_bg = QColor(255, 255, 255, 228)
            plate_border = QColor(255, 255, 255, 245)
        painter.setBrush(plate_bg)
        painter.setPen(QPen(plate_border, 0.8))
        painter.drawRoundedRect(plate_rect, plate_size * 0.24, plate_size * 0.24)

        # Draw actual application / file icon centered inside squircle plate
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if icon is not None:
            icon_rect = QRect(
                int(plate_rect.center().x() - icon_px / 2),
                int(plate_rect.center().y() - icon_px / 2),
                icon_px,
                icon_px,
            )
            icon.paint(painter, icon_rect)

        # Subtle pin / favorite badges near top-right of the icon plate
        meta = index.data(META_ROLE)
        if meta:
            pinned, favorite, _ = meta
            if pinned:
                pm = svg_pixmap("pin_filled", "#5EA8FF" if dark else "#007AFF", size=14)
                painter.drawPixmap(int(plate_rect.right() - 8), int(plate_rect.top() - 4), pm)
            elif favorite:
                pm = svg_pixmap("star_filled", "#FBBF24", size=14)
                painter.drawPixmap(int(plate_rect.right() - 8), int(plate_rect.top() - 4), pm)
            if pinned and favorite:
                pm = svg_pixmap("star_filled", "#FBBF24", size=12)
                painter.drawPixmap(int(plate_rect.left() - 6), int(plate_rect.top() - 3), pm)

        # Hover quick-action '...' bubble
        if is_hover:
            mrect = _more_button_rect(option.rect, icon_px)
            painter.setBrush(QColor(255, 255, 255, 36 if dark else 220))
            painter.setPen(QPen(QColor(255, 255, 255, 45 if dark else 20), 0.7))
            painter.drawEllipse(mrect)
            pm = svg_pixmap("more", "#F2F4F8" if dark else "#3C4250", size=13)
            painter.drawPixmap(int(mrect.center().x() - 6.5), int(mrect.center().y() - 6.5), pm)

        # Clean centered label underneath (no ugly redundant subtitle!)
        font = QFont(option.font)
        font.setWeight(QFont.Weight.Medium)
        font.setPointSize(9 if icon_px <= 40 else 10)
        painter.setFont(font)
        painter.setPen(QColor("#ECEFF5" if dark else "#24272E"))
        label_rect = QRectF(
            tile.left() + 6,
            plate_rect.bottom() + 8,
            tile.width() - 12,
            24,
        )
        text = painter.fontMetrics().elidedText(index.data() or "", Qt.TextElideMode.ElideRight, int(label_rect.width()))
        painter.drawText(label_rect, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, text)

        painter.restore()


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
        self.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.setWordWrap(False)
        self.setMouseTracking(True)
        self.setProperty("hover_row", -1)
        self.setProperty("dark", False)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setItemDelegate(CardDelegate(self))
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

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_grid_size()

    def mouseMoveEvent(self, event):
        item = self.itemAt(event.position().toPoint())
        row = self.row(item) if item else -1
        if row != self.property("hover_row"):
            self.setProperty("hover_row", row)
            self.viewport().update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.setProperty("hover_row", -1)
        self.viewport().update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            item = self.itemAt(pos)
            if item:
                mrect = _more_button_rect(self.visualItemRect(item), self._icon_px)
                if mrect.adjusted(-4, -4, 4, 4).contains(pos):
                    item_id = int(item.data(ROLE))
                    global_pos = self.viewport().mapToGlobal(pos)
                    event.accept()
                    QTimer.singleShot(0, lambda iid=item_id, gp=global_pos: self.menuRequested.emit(iid, gp))
                    return
            else:
                self.clearSelection()
                self.setCurrentRow(-1)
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
