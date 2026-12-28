from pathlib import Path
from PySide6.QtCore import Qt, QFileInfo, QRect, QRectF, QSize, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QComboBox, QDialog, QDialogButtonBox,
    QFileIconProvider, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QSlider, QStyle, QStyledItemDelegate, QVBoxLayout)

from desknest.ui.icons import svg_icon, svg_pixmap
from desknest.windows.icons import load_hd_icon

TYPES = {"shortcut": "快捷方式", "folder": "文件夹", "file": "文件", "web": "网页快捷方式"}
_TYPE_BADGES = {"shortcut": "应用", "folder": "文件夹", "file": "文件", "web": "网页"}


class _ScanItemDelegate(QStyledItemDelegate):
    """Spacious row delegate with rounded blue checkbox, icon, elided name and type pill."""

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), 40)

    def paint(self, painter, option, index):
        widget = self.parent()
        dark = bool(widget.property("dark"))
        hovered_row = widget.property("hover_row")
        is_hover = hovered_row == index.row()
        raw_state = index.data(Qt.ItemDataRole.CheckStateRole)
        checked = raw_state == Qt.CheckState.Checked or raw_state == Qt.CheckState.Checked.value
        item = index.data(Qt.ItemDataRole.UserRole)

        row_rect = QRectF(option.rect).adjusted(2, 2, -2, -2)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Row background highlight
        if checked or is_hover:
            if dark:
                bg = QColor(59, 130, 246, 30 if checked else 16) if (checked and not is_hover) else QColor(255, 255, 255, 18)
                if checked and is_hover:
                    bg = QColor(59, 130, 246, 44)
            else:
                bg = QColor(59, 130, 246, 20 if checked else 10) if (checked and not is_hover) else QColor(20, 28, 45, 10)
                if checked and is_hover:
                    bg = QColor(59, 130, 246, 32)
            painter.setBrush(bg)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(row_rect, 9, 9)

        # Rounded checkbox (16x16)
        cb = QRectF(row_rect.left() + 10, row_rect.center().y() - 8, 16, 16)
        if checked:
            painter.setBrush(QColor("#3B82F6"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(cb, 5, 5)
            pen = QPen(QColor("#FFFFFF"), 1.8)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            path = QPainterPath()
            path.moveTo(cb.left() + 4.0, cb.top() + 8.3)
            path.lineTo(cb.left() + 6.9, cb.top() + 11.2)
            path.lineTo(cb.left() + 12.1, cb.top() + 5.2)
            painter.drawPath(path)
        else:
            painter.setBrush(QColor(255, 255, 255, 10) if dark else QColor(255, 255, 255, 220))
            painter.setPen(QPen(QColor(255, 255, 255, 62) if dark else QColor(20, 28, 45, 58), 1.2))
            painter.drawRoundedRect(cb, 5, 5)

        # Icon (22x22)
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if icon is not None:
            icon.paint(painter, QRect(int(cb.right() + 11), int(row_rect.center().y() - 11), 22, 22))

        # Right-aligned muted type badge
        badge = _TYPE_BADGES.get(item.item_type if item else "file", "文件")
        b_font = QFont(option.font)
        b_font.setPointSize(9)
        painter.setFont(b_font)
        bw = painter.fontMetrics().horizontalAdvance(badge) + 14
        b_rect = QRectF(row_rect.right() - bw - 8, row_rect.center().y() - 10, bw, 20)
        painter.setBrush(QColor(255, 255, 255, 16) if dark else QColor(20, 28, 45, 12))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(b_rect, 6, 6)
        painter.setPen(QColor("#9AA3B5" if dark else "#6E7480"))
        painter.drawText(b_rect, Qt.AlignmentFlag.AlignCenter, badge)

        # Item name
        name_font = QFont(option.font)
        name_font.setPointSize(10)
        painter.setFont(name_font)
        painter.setPen(QColor("#F2F4F8" if dark else "#1D1D1F"))
        text_rect = QRectF(cb.right() + 42, row_rect.top(), b_rect.left() - (cb.right() + 52), row_rect.height())
        elided = painter.fontMetrics().elidedText(item.name if item else "", Qt.TextElideMode.ElideRight, int(text_rect.width()))
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided)

        painter.restore()


class _ScanListWidget(QListWidget):
    rowToggled = Signal()

    def __init__(self, dark: bool = False, parent=None):
        super().__init__(parent)
        self.setProperty("dark", dark)
        self.setProperty("hover_row", -1)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setMouseTracking(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setItemDelegate(_ScanItemDelegate(self))
        self.setStyleSheet(
            "QListWidget { background: transparent; border: none; outline: none; }"
            "QScrollBar:vertical { width: 5px; background: transparent; margin: 2px 0; }"
            f"QScrollBar::handle:vertical {{ background: {'rgba(255,255,255,48)' if dark else 'rgba(20,28,45,42)'}; border-radius: 2px; min-height: 30px; }}"
            "QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { background: none; height: 0; }"
        )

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
            item = self.itemAt(event.position().toPoint())
            if item and not item.isHidden():
                new_state = (
                    Qt.CheckState.Unchecked
                    if item.checkState() == Qt.CheckState.Checked
                    else Qt.CheckState.Checked
                )
                item.setCheckState(new_state)
                self.viewport().update()
                self.rowToggled.emit()
                event.accept()
                return
        super().mousePressEvent(event)


class _FramelessGlassDialog(QDialog):
    """Compact frameless rounded glass dialog matching DeskNest's main window."""

    def __init__(self, dark: bool = False, parent=None):
        super().__init__(parent)
        self._dark = dark
        self._drag_pos = None
        self._centered = False
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._centered and self.parentWidget() is not None:
            self._centered = True
            parent = self.parentWidget()
            if hasattr(parent, "sidebar") and parent.sidebar.isVisible():
                # Center optically over the right content workspace (clearing the sidebar and header).
                side_right = parent.sidebar.geometry().right() + 10
                content_center_x = side_right + (parent.width() - side_right) // 2
                content_center_y = 64 + (parent.height() - 64) // 2
                global_center = parent.mapToGlobal(parent.rect().topLeft())
                cx = global_center.x() + content_center_x
                cy = global_center.y() + content_center_y
            else:
                parent_geo = parent.frameGeometry()
                cx = parent_geo.center().x()
                cy = parent_geo.center().y()
            self.move(cx - self.width() // 2, cy - self.height() // 2)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.8, 0.8, -0.8, -0.8)
        bg = QColor(30, 36, 48, 240) if self._dark else QColor(249, 250, 253, 246)
        rim = QColor(255, 255, 255, 38) if self._dark else QColor(20, 28, 45, 28)
        painter.setBrush(bg)
        painter.setPen(QPen(rim, 1.0))
        painter.drawRoundedRect(rect, 16, 16)
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().toPoint().y() <= 44:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)


class ScanDialog(_FramelessGlassDialog):
    def __init__(self, items, categories, parent=None, dark: bool = False):
        if parent is not None and hasattr(parent, "dark_mode") and dark is False:
            dark = bool(parent.dark_mode)
        super().__init__(dark=dark, parent=parent)
        self.setWindowTitle("选择收纳")
        self.resize(580, 468)
        self._type_filter = "all"

        title_color = "#F5F7FB" if dark else "#1D1D1F"
        muted_color = "#9AA3B5" if dark else "#6E7480"
        border_col = "rgba(255,255,255,26)" if dark else "rgba(20,28,45,18)"

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(12)

        # Header
        header = QHBoxLayout()
        header.setSpacing(10)
        title_label = QLabel("选择收纳")
        title_label.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {title_color}; background: transparent;")
        header.addWidget(title_label)
        badge = QLabel(f"发现 {len(items)} 项")
        badge.setStyleSheet(
            f"font-size: 11px; color: {muted_color}; "
            f"background: {'rgba(255,255,255,16)' if dark else 'rgba(20,28,45,12)'}; "
            "border-radius: 9px; padding: 3px 9px;"
        )
        header.addWidget(badge)
        header.addStretch()
        close_btn = QPushButton()
        close_btn.setFixedSize(26, 26)
        close_btn.setAutoDefault(False)
        close_btn.setDefault(False)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setIcon(svg_icon("win_close", muted_color, size=12, stroke_width=1.6))
        close_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; border-radius: 7px; padding: 0; }"
            f"QPushButton:hover {{ background: {'rgba(255,255,255,22)' if dark else 'rgba(20,28,45,14)'}; }}"
        )
        close_btn.clicked.connect(self.reject)
        header.addWidget(close_btn)
        root.addLayout(header)

        # Toolbar: search + type filter pills + select all / clear
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        search_box = QFrame()
        search_box.setFixedHeight(30)
        search_box.setStyleSheet(
            f"QFrame {{ background: {'rgba(255,255,255,14)' if dark else '#FFFFFF'}; "
            f"border: 1px solid {border_col}; border-radius: 15px; }}"
        )
        sb_layout = QHBoxLayout(search_box)
        sb_layout.setContentsMargins(10, 0, 8, 0)
        sb_layout.setSpacing(6)
        s_icon = QLabel()
        s_icon.setPixmap(svg_pixmap("search", muted_color, size=13))
        s_icon.setStyleSheet("background: transparent; border: none;")
        sb_layout.addWidget(s_icon)
        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("筛选项目…")
        self.filter_input.setClearButtonEnabled(True)
        self.filter_input.setStyleSheet(
            f"QLineEdit {{ background: transparent; border: none; padding: 0; font-size: 12px; color: {title_color}; }}"
        )
        self.filter_input.textChanged.connect(self._apply_filter)
        self.filter_input.returnPressed.connect(self._apply_filter)
        sb_layout.addWidget(self.filter_input, 1)
        toolbar.addWidget(search_box, 1)

        seg_frame = QFrame()
        seg_frame.setFixedHeight(30)
        seg_frame.setStyleSheet(
            f"QFrame {{ background: {'rgba(255,255,255,12)' if dark else 'rgba(20,28,45,11)'}; "
            f"border: 1px solid {border_col}; border-radius: 15px; }}"
        )
        seg_layout = QHBoxLayout(seg_frame)
        seg_layout.setContentsMargins(3, 0, 3, 0)
        seg_layout.setSpacing(1)
        seg_group = QButtonGroup(self)
        seg_group.setExclusive(True)
        seg_btn_style = (
            f"QPushButton {{ background: transparent; border: none; border-radius: 11px; "
            f"padding: 0 9px; font-size: 11px; color: {muted_color}; }}"
            f"QPushButton:hover {{ color: {title_color}; }}"
            f"QPushButton:checked {{ background: {'rgba(255,255,255,38)' if dark else '#FFFFFF'}; "
            f"color: {title_color}; font-weight: 600; }}"
        )
        for idx, (key, label) in enumerate((("all", "全部"), ("shortcut", "应用"), ("folder", "文件夹"), ("file", "文件"))):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setAutoDefault(False)
            btn.setDefault(False)
            btn.setFixedHeight(22)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(seg_btn_style)
            if idx == 0:
                btn.setChecked(True)
            seg_group.addButton(btn)
            btn.clicked.connect(lambda checked=False, k=key: self._set_type(k))
            seg_layout.addWidget(btn, 0, Qt.AlignmentFlag.AlignVCenter)
        toolbar.addWidget(seg_frame)

        text_btn_style = (
            f"QPushButton {{ background: transparent; border: none; border-radius: 8px; "
            f"padding: 4px 8px; font-size: 12px; color: {muted_color}; }}"
            f"QPushButton:hover {{ color: {title_color}; background: {'rgba(255,255,255,16)' if dark else 'rgba(20,28,45,10)'}; }}"
        )
        self.select_all_btn = QPushButton("全选")
        self.select_all_btn.setAutoDefault(False)
        self.select_all_btn.setDefault(False)
        self.select_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.select_all_btn.setStyleSheet(text_btn_style)
        self.select_all_btn.clicked.connect(self._toggle_select_all)
        toolbar.addWidget(self.select_all_btn)

        clear_btn = QPushButton("清空")
        clear_btn.setAutoDefault(False)
        clear_btn.setDefault(False)
        clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_btn.setStyleSheet(text_btn_style)
        clear_btn.clicked.connect(lambda: self._select(Qt.CheckState.Unchecked))
        toolbar.addWidget(clear_btn)
        root.addLayout(toolbar)

        # Item list
        self.list_widget = _ScanListWidget(dark=dark, parent=self)
        self.list_widget.rowToggled.connect(self._update_count)
        icons = QFileIconProvider()
        for item in items:
            row = QListWidgetItem(item.name)
            row.setData(Qt.ItemDataRole.UserRole, item)
            row.setToolTip(item.path)
            row.setIcon(load_hd_icon(item.path, icons))
            row.setCheckState(Qt.CheckState.Unchecked)
            self.list_widget.addItem(row)
        root.addWidget(self.list_widget, 1)

        # Divider
        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet(f"background: {border_col}; border: none;")
        root.addWidget(divider)

        # Footer
        footer = QHBoxLayout()
        footer.setSpacing(10)
        to_label = QLabel("收纳到")
        to_label.setStyleSheet(f"font-size: 12px; color: {muted_color}; background: transparent;")
        footer.addWidget(to_label)

        self.category = QComboBox()
        self.category.setFixedHeight(30)
        self.category.setMinimumWidth(96)
        self.category.setStyleSheet(
            f"QComboBox {{ background: {'rgba(255,255,255,16)' if dark else '#FFFFFF'}; "
            f"border: 1px solid {border_col}; border-radius: 9px; padding: 0 10px; font-size: 12px; color: {title_color}; }}"
            f"QComboBox::drop-down {{ border: none; width: 18px; }}"
            f"QComboBox QAbstractItemView {{ background: {'#252B38' if dark else '#FFFFFF'}; "
            f"color: {title_color}; border: 1px solid {border_col}; selection-background-color: #3B82F6; }}"
        )
        for category in categories:
            self.category.addItem(category.name, category.id)
        footer.addWidget(self.category)

        self.selected_label = QLabel()
        self.selected_label.setStyleSheet(f"font-size: 12px; color: {muted_color}; background: transparent;")
        footer.addWidget(self.selected_label)
        footer.addStretch()

        cancel_btn = QPushButton("取消")
        cancel_btn.setFixedHeight(30)
        cancel_btn.setAutoDefault(False)
        cancel_btn.setDefault(False)
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.setStyleSheet(
            f"QPushButton {{ background: {'rgba(255,255,255,16)' if dark else 'rgba(20,28,45,12)'}; "
            f"border: none; border-radius: 15px; padding: 0 14px; font-size: 12px; color: {title_color}; }}"
            f"QPushButton:hover {{ background: {'rgba(255,255,255,28)' if dark else 'rgba(20,28,45,22)'}; }}"
        )
        cancel_btn.clicked.connect(self.reject)

        self.ok_btn = QPushButton("收纳所选")
        self.ok_btn.setFixedHeight(30)
        self.ok_btn.setAutoDefault(False)
        self.ok_btn.setDefault(False)
        self.ok_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ok_btn.setStyleSheet(
            "QPushButton { background: #3B82F6; border: none; border-radius: 15px; "
            "padding: 0 16px; font-size: 12px; font-weight: 600; color: #FFFFFF; }"
            "QPushButton:hover { background: #2563EB; }"
            "QPushButton:disabled { background: rgba(59,130,246,90); color: rgba(255,255,255,140); }"
        )
        self.ok_btn.clicked.connect(self._accept)
        footer.addWidget(cancel_btn)
        footer.addWidget(self.ok_btn)
        root.addLayout(footer)

        self._update_count()

    def _set_type(self, kind: str):
        self._type_filter = kind
        self._apply_filter()

    def _visible_rows(self):
        return [
            self.list_widget.item(i)
            for i in range(self.list_widget.count())
            if not self.list_widget.item(i).isHidden()
        ]

    def _toggle_select_all(self):
        visible = self._visible_rows()
        if not visible:
            return
        all_checked = all(r.checkState() == Qt.CheckState.Checked for r in visible)
        self._select(Qt.CheckState.Unchecked if all_checked else Qt.CheckState.Checked)

    def _apply_filter(self):
        words = self.filter_input.text().strip().casefold().split()
        for i in range(self.list_widget.count()):
            row = self.list_widget.item(i)
            item = row.data(Qt.ItemDataRole.UserRole)
            match_type = (
                self._type_filter == "all"
                or (self._type_filter == "shortcut" and item.item_type in ("shortcut", "web"))
                or item.item_type == self._type_filter
            )
            match_text = all(w in (item.name + " " + item.path).casefold() for w in words)
            row.setHidden(not (match_type and match_text))
        self._update_count()

    def _select(self, state):
        # Select/clear only currently visible rows; global selection persists across filters.
        for row in self._visible_rows():
            row.setCheckState(state)
        self.list_widget.viewport().update()
        self._update_count()

    def _update_count(self):
        count = len(self.selected_items())
        self.selected_label.setText(f"已选 {count} 项")
        self.ok_btn.setEnabled(count > 0)

    def selected_items(self):
        return [
            self.list_widget.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self.list_widget.count())
            if self.list_widget.item(i).checkState() == Qt.CheckState.Checked
        ]

    def selected_category_id(self):
        return self.category.currentData()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.filter_input.hasFocus():
            self._apply_filter()
            event.accept()
            return
        super().keyPressEvent(event)

    def _accept(self):
        if not self.selected_items():
            return
        self.accept()

class RestoreDialog(QDialog):
    def __init__(self, backups, parent=None):
        super().__init__(parent)
        self.setWindowTitle("恢复应用布局")
        self.resize(620, 420)
        layout = QVBoxLayout(self)
        label = QLabel("恢复分区、项目引用、排序和设置。恢复前会自动保存当前状态。\n备份不包含原始文件内容或 Windows 桌面图标坐标。")
        label.setWordWrap(True)
        layout.addWidget(label)
        self.list_widget = QListWidget()
        for path in backups:
            row = QListWidgetItem(path.name)
            row.setData(Qt.ItemDataRole.UserRole, str(path))
            self.list_widget.addItem(row)
        if backups:
            self.list_widget.setCurrentRow(0)
        layout.addWidget(self.list_widget)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("恢复")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_backup(self):
        row = self.list_widget.currentItem()
        return Path(row.data(Qt.ItemDataRole.UserRole)) if row else None

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.filter_input.hasFocus():
            self._apply_filter()
            event.accept()
            return
        super().keyPressEvent(event)

    def _accept(self):
        if self.selected_backup() and QMessageBox.question(self, "确认恢复", "使用选中的备份恢复 DeskNest？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.accept()


class CategoryNameDialog(_FramelessGlassDialog):
    """Compact redesigned dialog for creating or renaming a category."""

    def __init__(self, title: str = "新建分区", initial_text: str = "",
                 confirm_text: str = "创建", show_suggestions: bool = True,
                 dark: bool = False, parent=None):
        super().__init__(dark=dark, parent=parent)
        self.setWindowTitle(title)
        self.setFixedWidth(316)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(10)

        # Header
        header = QHBoxLayout()
        header.setSpacing(8)
        title_label = QLabel(title)
        title_color = "#F5F7FB" if dark else "#1D1D1F"
        title_label.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {title_color}; background: transparent;")
        header.addWidget(title_label)
        header.addStretch()
        close_btn = QPushButton()
        close_btn.setFixedSize(24, 24)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_icon_color = "#9AA3B5" if dark else "#6E7480"
        close_btn.setIcon(svg_icon("win_close", close_icon_color, size=12, stroke_width=1.6))
        close_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; border-radius: 7px; padding: 0; }"
            f"QPushButton:hover {{ background: {'rgba(255,255,255,22)' if dark else 'rgba(20,28,45,14)'}; }}"
        )
        close_btn.clicked.connect(self.reject)
        header.addWidget(close_btn)
        root.addLayout(header)

        # Input box with embedded counter
        box = QFrame()
        box.setFixedHeight(36)
        box_bg = "rgba(255,255,255,14)" if dark else "#FFFFFF"
        box_border = "rgba(82,155,255,190)" if dark else "rgba(0,122,255,180)"
        box.setStyleSheet(
            f"QFrame {{ background: {box_bg}; border: 1.5px solid {box_border}; border-radius: 10px; }}"
        )
        b_layout = QHBoxLayout(box)
        b_layout.setContentsMargins(10, 0, 10, 0)
        b_layout.setSpacing(6)
        self.input = QLineEdit(initial_text)
        self.input.setPlaceholderText("例如：学习、影音、开发…")
        self.input.setMaxLength(50)
        self.input.setStyleSheet(
            f"QLineEdit {{ background: transparent; border: none; padding: 0; font-size: 13px; color: {title_color}; }}"
        )
        self.counter = QLabel(f"{len(initial_text)}/50")
        self.counter.setStyleSheet(
            f"font-size: 11px; color: {'#7D8799' if dark else '#8C93A0'}; background: transparent; border: none;"
        )
        b_layout.addWidget(self.input, 1)
        b_layout.addWidget(self.counter)
        root.addWidget(box)

        # Compact quick-pick chips
        if show_suggestions:
            chips = QHBoxLayout()
            chips.setSpacing(6)
            chip_bg = "rgba(255,255,255,14)" if dark else "rgba(20,28,45,10)"
            chip_hover = "rgba(255,255,255,28)" if dark else "rgba(20,28,45,20)"
            chip_color = "#C8D0DF" if dark else "#4B5260"
            chip_style = (
                f"QPushButton {{ background: {chip_bg}; border: none; border-radius: 10px; "
                f"padding: 3px 10px; font-size: 11px; color: {chip_color}; }}"
                f"QPushButton:hover {{ background: {chip_hover}; color: {title_color}; }}"
            )
            for name in ("学习", "影音", "开发", "素材"):
                btn = QPushButton(name)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setStyleSheet(chip_style)
                btn.clicked.connect(lambda checked=False, n=name: self.input.setText(n))
                chips.addWidget(btn)
            chips.addStretch()
            root.addLayout(chips)

        # Buttons
        actions = QHBoxLayout()
        actions.setContentsMargins(0, 4, 0, 0)
        actions.setSpacing(8)
        actions.addStretch()
        cancel_btn = QPushButton("取消")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.setFixedHeight(30)
        cancel_btn.setStyleSheet(
            f"QPushButton {{ background: {'rgba(255,255,255,16)' if dark else 'rgba(20,28,45,12)'}; "
            f"border: none; border-radius: 15px; padding: 0 14px; font-size: 12px; color: {title_color}; }}"
            f"QPushButton:hover {{ background: {'rgba(255,255,255,28)' if dark else 'rgba(20,28,45,22)'}; }}"
        )
        cancel_btn.clicked.connect(self.reject)

        self.confirm_btn = QPushButton(confirm_text)
        self.confirm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.confirm_btn.setFixedHeight(30)
        self.confirm_btn.setDefault(True)
        self.confirm_btn.setStyleSheet(
            "QPushButton { background: #3B82F6; border: none; border-radius: 15px; "
            "padding: 0 16px; font-size: 12px; font-weight: 600; color: #FFFFFF; }"
            "QPushButton:hover { background: #2563EB; }"
            "QPushButton:disabled { background: rgba(59,130,246,90); color: rgba(255,255,255,140); }"
        )
        self.confirm_btn.clicked.connect(self._submit)
        actions.addWidget(cancel_btn)
        actions.addWidget(self.confirm_btn)
        root.addLayout(actions)

        self.input.textChanged.connect(self._update_state)
        self.input.returnPressed.connect(self._submit)
        self._update_state(initial_text)
        self.input.selectAll()
        self.input.setFocus()
        self.adjustSize()

    def _update_state(self, text: str):
        self.counter.setText(f"{len(text)}/50")
        self.confirm_btn.setEnabled(bool(text.strip()))

    def _submit(self):
        if self.input.text().strip():
            self.accept()

    def category_name(self) -> str:
        return self.input.text().strip()


class ConfirmDialog(_FramelessGlassDialog):
    """Compact frameless rounded confirmation dialog for destructive or key actions."""

    def __init__(self, title: str, message: str, confirm_text: str = "删除",
                 danger: bool = True, dark: bool = False, parent=None):
        super().__init__(dark=dark, parent=parent)
        self.setWindowTitle(title)
        self.setFixedWidth(312)
        title_color = "#F5F7FB" if dark else "#1D1D1F"
        body_color = "#B0B8C7" if dark else "#5C6370"

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 15, 18, 15)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(8)
        title_label = QLabel(title)
        title_label.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {title_color}; background: transparent;")
        header.addWidget(title_label)
        header.addStretch()
        close_btn = QPushButton()
        close_btn.setFixedSize(24, 24)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setIcon(svg_icon("win_close", "#9AA3B5" if dark else "#6E7480", size=12, stroke_width=1.6))
        close_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; border-radius: 7px; padding: 0; }"
            f"QPushButton:hover {{ background: {'rgba(255,255,255,22)' if dark else 'rgba(20,28,45,14)'}; }}"
        )
        close_btn.clicked.connect(self.reject)
        header.addWidget(close_btn)
        root.addLayout(header)

        body = QLabel(message)
        body.setWordWrap(True)
        body.setStyleSheet(f"font-size: 12px; color: {body_color}; background: transparent; line-height: 1.5;")
        root.addWidget(body)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 4, 0, 0)
        actions.setSpacing(8)
        actions.addStretch()

        cancel_btn = QPushButton("取消")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.setFixedHeight(28)
        cancel_btn.setStyleSheet(
            f"QPushButton {{ background: {'rgba(255,255,255,16)' if dark else 'rgba(20,28,45,12)'}; "
            f"border: none; border-radius: 14px; padding: 0 14px; font-size: 12px; color: {title_color}; }}"
            f"QPushButton:hover {{ background: {'rgba(255,255,255,28)' if dark else 'rgba(20,28,45,22)'}; }}"
        )
        cancel_btn.clicked.connect(self.reject)

        primary_bg = "#EF4444" if danger else "#3B82F6"
        primary_hover = "#DC2626" if danger else "#2563EB"
        confirm_btn = QPushButton(confirm_text)
        confirm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        confirm_btn.setFixedHeight(28)
        confirm_btn.setStyleSheet(
            f"QPushButton {{ background: {primary_bg}; border: none; border-radius: 14px; "
            f"padding: 0 16px; font-size: 12px; font-weight: 600; color: #FFFFFF; }}"
            f"QPushButton:hover {{ background: {primary_hover}; }}"
        )
        confirm_btn.clicked.connect(self.accept)

        actions.addWidget(cancel_btn)
        actions.addWidget(confirm_btn)
        root.addLayout(actions)
        self.adjustSize()


class OpacityDialog(_FramelessGlassDialog):
    changed = Signal(int)

    def __init__(self, value: int = 60, dark: bool = False, parent=None):
        super().__init__(dark=dark, parent=parent)
        self.setWindowTitle("背景透明度")
        self.setFixedWidth(320)
        title_color = "#F5F7FB" if dark else "#1D1D1F"
        muted_color = "#9AA3B5" if dark else "#6E7480"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        top = QHBoxLayout()
        title = QLabel("背景透明度")
        title.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {title_color}; background: transparent;")
        top.addWidget(title)
        top.addStretch()
        self.value_label = QLabel(f"{value}%")
        self.value_label.setMinimumWidth(40)
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.value_label.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {muted_color}; background: transparent;")
        top.addWidget(self.value_label)
        layout.addLayout(top)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(15, 100)
        self.slider.setValue(max(15, min(100, int(value))))
        self.slider.valueChanged.connect(self._on_change)
        layout.addWidget(self.slider)

        row = QHBoxLayout()
        row.setSpacing(8)
        reset_btn = QPushButton("恢复默认")
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.setFixedHeight(28)
        reset_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; border-radius: 14px; "
            f"padding: 0 10px; font-size: 12px; color: {muted_color}; }}"
            f"QPushButton:hover {{ color: {title_color}; background: {'rgba(255,255,255,16)' if dark else 'rgba(20,28,45,12)'}; }}"
        )
        reset_btn.clicked.connect(lambda: self.slider.setValue(60))
        row.addWidget(reset_btn)
        row.addStretch()

        cancel_btn = QPushButton("取消")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.setFixedHeight(28)
        cancel_btn.setStyleSheet(
            f"QPushButton {{ background: {'rgba(255,255,255,16)' if dark else 'rgba(20,28,45,12)'}; "
            f"border: none; border-radius: 14px; padding: 0 14px; font-size: 12px; color: {title_color}; }}"
            f"QPushButton:hover {{ background: {'rgba(255,255,255,28)' if dark else 'rgba(20,28,45,22)'}; }}"
        )
        cancel_btn.clicked.connect(self.reject)

        ok_btn = QPushButton("确定")
        ok_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ok_btn.setFixedHeight(28)
        ok_btn.setStyleSheet(
            "QPushButton { background: #3B82F6; border: none; border-radius: 14px; "
            "padding: 0 16px; font-size: 12px; font-weight: 600; color: #FFFFFF; }"
            "QPushButton:hover { background: #2563EB; }"
        )
        ok_btn.clicked.connect(self.accept)
        row.addWidget(cancel_btn)
        row.addWidget(ok_btn)
        layout.addLayout(row)
        self.adjustSize()

    def _on_change(self, val: int):
        self.value_label.setText(f"{val}%")
        self.changed.emit(val)

    def value(self) -> int:
        return int(self.slider.value())
