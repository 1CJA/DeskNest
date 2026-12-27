from pathlib import Path
from PySide6.QtCore import Qt, QFileInfo, QRectF, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSlider, QVBoxLayout, QFileIconProvider)

from desknest.ui.icons import svg_icon

TYPES = {"shortcut":"快捷方式", "folder":"文件夹", "file":"文件", "web":"网页快捷方式"}

class ScanDialog(QDialog):
    def __init__(self, items, categories, parent=None):
        super().__init__(parent)
        self.setWindowTitle("选择收纳")
        self.resize(720, 540)
        layout = QVBoxLayout(self)
        label = QLabel(f"发现 {len(items)} 个未收纳项目。选择要添加的内容，原文件会保留在桌面。")
        label.setWordWrap(True)
        layout.addWidget(label)
        controls = QHBoxLayout()
        controls.addWidget(QLabel("收纳到"))
        self.category = QComboBox()
        for category in categories:
            self.category.addItem(category.name, category.id)
        controls.addWidget(self.category)
        controls.addStretch()
        for text, state in (("全选", Qt.CheckState.Checked), ("清空", Qt.CheckState.Unchecked)):
            button = QPushButton(text)
            button.clicked.connect(lambda checked=False,s=state: self._select(s))
            controls.addWidget(button)
        layout.addLayout(controls)
        self.list_widget = QListWidget()
        self.list_widget.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        icons = QFileIconProvider()
        for item in items:
            row = QListWidgetItem(f"{item.name} · {TYPES.get(item.item_type, '文件')}")
            row.setData(Qt.ItemDataRole.UserRole, item)
            row.setToolTip(item.path)
            row.setIcon(icons.icon(QFileInfo(item.path)))
            row.setCheckState(Qt.CheckState.Checked if item.item_type in ("shortcut", "web") else Qt.CheckState.Unchecked)
            self.list_widget.addItem(row)
        layout.addWidget(self.list_widget)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("收纳所选")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _select(self, state):
        for i in range(self.list_widget.count()):
            self.list_widget.item(i).setCheckState(state)

    def selected_items(self):
        return [self.list_widget.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list_widget.count())
                if self.list_widget.item(i).checkState() == Qt.CheckState.Checked]

    def selected_category_id(self):
        return self.category.currentData()

    def _accept(self):
        if not self.selected_items():
            QMessageBox.information(self, "选择项目", "请至少选择一个项目。")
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

    def _accept(self):
        if self.selected_backup() and QMessageBox.question(self, "确认恢复", "使用选中的备份恢复 DeskNest？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.accept()


class _FramelessGlassDialog(QDialog):
    """Compact frameless rounded glass dialog matching DeskNest's main window."""

    def __init__(self, dark: bool = False, parent=None):
        super().__init__(parent)
        self._dark = dark
        self._drag_pos = None
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)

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
