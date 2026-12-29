from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import os
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QFileInfo,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    QRect,
    QSize,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFileIconProvider,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStyle,
    QSystemTrayIcon,
    QVBoxLayout,
)

from desknest import __version__
from desknest.services.backup import BackupService
from desknest.services.launcher import Launcher
from desknest.services.monitor import DesktopMonitor
from desknest.services.scanner import DesktopScanner
from desknest.ui.dialogs import TYPES, CategoryNameDialog, ConfirmDialog, OpacityDialog, RestoreDialog, ScanDialog
from desknest.ui.icons import app_icon, svg_icon, svg_pixmap
from desknest.ui.theme import stylesheet
from desknest.ui.widgets import (
    FAVORITES_ID,
    COUNT_ROLE,
    META_ROLE,
    ROLE,
    Background,
    CategoryListWidget,
    FileDropLabel,
    GlassTooltip,
    ItemGrid,
    SegmentedFilter,
    ToastLabel,
    make_glass_menu,
)
from desknest.windows.backdrop import apply_window_effects, enable_taskbar_minimize, update_round_region
from desknest.windows.hotkey import GlobalHotkey
from desknest.windows.icons import load_hd_icon
from desknest.windows.startup import is_startup_enabled, set_startup_enabled


class ScanWorker(QThread):
    resultReady = Signal(object, object)
    failed = Signal(str)

    def run(self):
        import pythoncom

        pythoncom.CoInitialize()
        try:
            scanner = DesktopScanner()
            self.resultReady.emit(scanner.scan(), scanner.warnings)
        except Exception as error:
            logging.exception("Desktop scan failed")
            self.failed.emit(str(error))
        finally:
            pythoncom.CoUninitialize()


class MainWindow(QMainWindow):
    def __init__(self, database, integrations=True):
        super().__init__()
        self.database = database
        self.backups = BackupService(database)
        self.launcher = Launcher()
        self.current_category_id = None
        self.current_view = "all"  # "all" | "favorites" | "category"
        self.type_filter = "all"   # "all" | "shortcut" | "folder" | "file" | "web"
        self.dark_mode = database.setting("theme", "light") == "dark"
        self._allow_close = False
        self._scan_worker = None
        self._icon_cache = {}
        self._drag_pos: QPoint | None = None
        self._integrations = integrations
        self._anim_group: QParallelAnimationGroup | None = None
        self._saved_geometry: QRect | None = None
        self.icons = QFileIconProvider()

        self.setWindowTitle(f"DeskNest · 桌屿 {__version__}")
        self.setWindowIcon(app_icon())
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(860, 560)
        self.resize(1100, 700)

        self._build()
        # Keep statusBar functionally alive for tests & accessibility, visually clean.
        self.statusBar().setFixedHeight(0)
        self.statusBar().setVisible(False)
        self.tray = None
        self.hotkey = None
        if integrations:
            self._build_tray()
            self.hotkey = GlobalHotkey(self)
            self.hotkey.activated.connect(self._toggle_window)
            self.monitor = DesktopMonitor(DesktopScanner(), self)
            self.monitor.changed.connect(self._desktop_changed)
        self.refresh()
        self._apply_theme()
        self._notify("拖入桌面图标即可收纳 · 点击启动 · Ctrl+Z 撤销", 4500)
        if self.hotkey and not self.hotkey.registered:
            self._notify("Ctrl+Alt+Space 已被占用，可从托盘打开 DeskNest", 6000)

    def _notify(self, message: str, timeout: int = 4500):
        self.statusBar().showMessage(message, timeout)

    def _toast(self, message: str, timeout: int = 5000):
        if hasattr(self, "toast"):
            self.toast.show_message(message, timeout)

    def _build(self):
        self.root = Background()
        self.root.filesDropped.connect(self._queue_file_import)
        outer = QHBoxLayout(self.root)
        outer.setContentsMargins(14, 14, 14, 14)
        outer.setSpacing(20)

        # ---- Floating Inset Frosted Sidebar ----
        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(212)
        side = QVBoxLayout(self.sidebar)
        side.setContentsMargins(12, 14, 12, 12)
        side.setSpacing(10)

        # Top brand title (clean text only)
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(10, 4, 4, 4)
        brand = QLabel("DeskNest")
        brand.setObjectName("brand")
        brand_row.addWidget(brand)
        brand_row.addStretch()
        side.addLayout(brand_row)
        side.addSpacing(4)

        # Small header above categories with '+' button
        heading = QHBoxLayout()
        heading.setContentsMargins(2, 0, 2, 0)
        cat_label = QLabel("导航与分区")
        cat_label.setObjectName("sidebar_heading")
        heading.addWidget(cat_label)
        heading.addStretch()
        self.add_cat_button = QPushButton()
        self.add_cat_button.setObjectName("icon_btn")
        self.add_cat_button.setFixedSize(24, 24)
        self.add_cat_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_cat_button.clicked.connect(self._create_category)
        heading.addWidget(self.add_cat_button)
        side.addLayout(heading)

        self.categories = CategoryListWidget()
        self.categories.itemSelectionChanged.connect(self._category_changed)
        self.categories.itemDropped.connect(lambda i, c: QTimer.singleShot(0, lambda: self._move_item(i, c)))
        self.categories.categoryDropped.connect(lambda i, t: QTimer.singleShot(0, lambda: self._reorder_categories(i, t)))
        self.categories.filesDropped.connect(self._queue_file_import)
        self.categories.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.categories.customContextMenuRequested.connect(self._category_context_menu)
        self.categories.menuRequested.connect(self._show_category_menu_at)
        side.addWidget(self.categories, 1)

        # Minimal bottom icon-only footer strip
        footer = QHBoxLayout()
        footer.setContentsMargins(10, 4, 10, 0)
        self.footer_settings_btn = QPushButton()
        self.footer_settings_btn.setObjectName("icon_btn")
        self.footer_settings_btn.setFixedSize(30, 30)
        self.footer_settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.footer_settings_btn.clicked.connect(self._settings_menu_from_footer)

        self.footer_theme_btn = QPushButton()
        self.footer_theme_btn.setObjectName("icon_btn")
        self.footer_theme_btn.setFixedSize(30, 30)
        self.footer_theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.footer_theme_btn.clicked.connect(self._toggle_theme)

        footer.addWidget(self.footer_settings_btn)
        footer.addStretch()
        footer.addWidget(self.footer_theme_btn)
        side.addLayout(footer)
        outer.addWidget(self.sidebar)

        # ---- Right Main Glass Content Area ----
        content = QVBoxLayout()
        content.setContentsMargins(4, 8, 10, 4)
        content.setSpacing(14)

        # Unified minimalist top header
        header = QHBoxLayout()
        header.setSpacing(10)
        self.section_title = QLabel("全部项目")
        self.section_title.setObjectName("section_title")
        header.addWidget(self.section_title)
        header.addStretch(1)

        # Spotlight-style translucent pill search capsule
        self.search_box = QFrame()
        self.search_box.setObjectName("search_box")
        self.search_box.setFixedHeight(34)
        self.search_box.setMinimumWidth(220)
        self.search_box.setMaximumWidth(320)
        s_layout = QHBoxLayout(self.search_box)
        s_layout.setContentsMargins(12, 0, 8, 0)
        s_layout.setSpacing(6)
        self.search_icon = QLabel()
        self.search_icon.setFixedSize(15, 15)
        s_layout.addWidget(self.search_icon)
        self.search = QLineEdit()
        self.search.setAcceptDrops(False)
        self.search.setObjectName("search")
        self.search.setPlaceholderText("搜索应用、文件…")
        self.search.setClearButtonEnabled(False)
        self.search.textChanged.connect(self._on_search_changed)
        s_layout.addWidget(self.search, 1)
        self.search_clear_btn = QPushButton()
        self.search_clear_btn.setObjectName("search_clear")
        self.search_clear_btn.setFixedSize(20, 20)
        self.search_clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_clear_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.search_clear_btn.hide()
        self.search_clear_btn.clicked.connect(self.search.clear)
        s_layout.addWidget(self.search_clear_btn)
        header.addWidget(self.search_box, 1)

        # Soft frosted glass scan button
        self.scan_button = QPushButton("扫描桌面")
        self.scan_button.setObjectName("glass_pill")
        self.scan_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.scan_button.clicked.connect(self._scan_desktop)
        header.addWidget(self.scan_button)

        header.addSpacing(6)

        # Windows-style minimize / maximize / close controls on top-right
        win_controls = QHBoxLayout()
        win_controls.setSpacing(2)
        self.win_min_btn = QPushButton()
        self.win_min_btn.setObjectName("win_btn")
        self.win_min_btn.setFixedSize(32, 30)
        self.win_min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.win_min_btn.clicked.connect(self._minimize_animated)

        self.win_max_btn = QPushButton()
        self.win_max_btn.setObjectName("win_btn")
        self.win_max_btn.setFixedSize(32, 30)
        self.win_max_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.win_max_btn.clicked.connect(self._toggle_maximize)

        self.win_close_btn = QPushButton()
        self.win_close_btn.setObjectName("win_close_btn")
        self.win_close_btn.setFixedSize(32, 30)
        self.win_close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.win_close_btn.clicked.connect(self.close)

        self._win_tooltip = GlassTooltip(self)
        self._win_tip_map = {
            self.win_min_btn: "最小化",
            self.win_max_btn: "最大化",
            self.win_close_btn: "关闭",
        }
        for btn in self._win_tip_map:
            btn.installEventFilter(self)

        win_controls.addWidget(self.win_min_btn)
        win_controls.addWidget(self.win_max_btn)
        win_controls.addWidget(self.win_close_btn)
        header.addLayout(win_controls)
        content.addLayout(header)

        # Subtle segmented filter pills + item count
        sub_row = QHBoxLayout()
        sub_row.setSpacing(10)
        self.filter_bar = SegmentedFilter([
            ("all", "全部"),
            ("shortcut", "应用"),
            ("folder", "文件夹"),
            ("file", "文件"),
            ("web", "网页"),
        ])
        self.filter_bar.changed.connect(self._filter_changed)
        sub_row.addWidget(self.filter_bar)
        sub_row.addStretch()
        self.count_label = QLabel()
        self.count_label.setObjectName("muted")
        sub_row.addWidget(self.count_label)
        content.addLayout(sub_row)

        # Empty state (dashed glass drop zone)
        self.empty = FileDropLabel("将桌面图标拖到这里\n支持快捷方式、文件和文件夹，原文件保留在桌面。")
        self.empty.filesDropped.connect(self._queue_file_import)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setObjectName("muted")
        self.empty.setWordWrap(True)
        content.addWidget(self.empty, 1)

        # Borderless Launchpad icon grid
        self.item_list = ItemGrid()
        self.item_list.filesDropped.connect(self._queue_file_import)
        self.item_list.itemClicked.connect(self._on_item_clicked)
        self.item_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.item_list.customContextMenuRequested.connect(self._context_menu)
        self.item_list.menuRequested.connect(self._show_item_menu_at)
        self.item_list.reorderRequested.connect(lambda i, t: QTimer.singleShot(0, lambda: self._reorder_items(i, t)))
        content.addWidget(self.item_list, 1)

        outer.addLayout(content, 1)
        self.setCentralWidget(self.root)

        self.toast = ToastLabel(self.root)

        # Keyboard shortcuts
        QApplication.instance().installEventFilter(self)
        self.undo_action = QAction("撤销上次操作", self)
        self.undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        self.undo_action.triggered.connect(self._undo)
        self.addAction(self.undo_action)

        search_action = QAction(self)
        search_action.setShortcut(QKeySequence.StandardKey.Find)
        search_action.triggered.connect(self.search.setFocus)
        self.addAction(search_action)

        esc_action = QAction(self)
        esc_action.setShortcut(QKeySequence(Qt.Key.Key_Escape))
        esc_action.triggered.connect(self._handle_escape)
        self.addAction(esc_action)

        launch_action = QAction(self.item_list)
        launch_action.setShortcut(QKeySequence(Qt.Key.Key_Return))
        launch_action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        launch_action.triggered.connect(
            lambda: self._launch_item(self.item_list.currentItem().data(ROLE))
            if self.item_list.currentItem()
            else None
        )
        self.item_list.addAction(launch_action)

        select_all_action = QAction(self)
        select_all_action.setShortcut(QKeySequence.StandardKey.SelectAll)
        select_all_action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        select_all_action.triggered.connect(self._select_all_items)
        self.addAction(select_all_action)

        delete_action = QAction(self)
        delete_action.setShortcut(QKeySequence.StandardKey.Delete)
        delete_action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        delete_action.triggered.connect(self._delete_selected_items_shortcut)
        self.addAction(delete_action)

    def eventFilter(self, watched, event):
        if hasattr(self, "_win_tip_map") and watched in self._win_tip_map:
            etype = event.type()
            if etype == QEvent.Type.Enter:
                self._win_tooltip.schedule(watched, self._win_tip_map[watched], self.dark_mode)
            elif etype in (QEvent.Type.Leave, QEvent.Type.MouseButtonPress, QEvent.Type.Hide):
                self._win_tooltip.cancel()
        if event.type() == QEvent.Type.WindowDeactivate and watched is self:
            if hasattr(self, "_win_tooltip"):
                self._win_tooltip.cancel()
            if QApplication.activeModalWidget() is None and hasattr(self, "item_list"):
                self.item_list.clearSelection()
                self.item_list.setCurrentRow(-1)
                self.item_list.setProperty("hover_row", -1)
                self.item_list.viewport().update()
        elif event.type() == QEvent.Type.MouseButtonPress:
            in_this_window = watched is self or (hasattr(watched, "window") and watched.window() is self)
            if in_this_window:
                if hasattr(self, "search") and self.search.hasFocus() and watched is not self.search:
                    if not (hasattr(watched, "parentWidget") and self.search.isAncestorOf(watched)):
                        self.search.clearFocus()
                if hasattr(self, "item_list") and watched is not self.item_list and watched is not self.item_list.viewport():
                    if not (hasattr(watched, "parentWidget") and self.item_list.isAncestorOf(watched)):
                        self.item_list.clearSelection()
                        self.item_list.setCurrentRow(-1)
        return super().eventFilter(watched, event)

    # ---- Frameless Window Dragging & Resize ----
    def nativeEvent(self, event_type, message):
        if sys.platform == "win32" and message is not None and not self.isMaximized():
            try:
                addr = int(message)
                if not addr:
                    return super().nativeEvent(event_type, message)
                msg = wintypes.MSG.from_address(addr)
                if msg.message == 0x0084:  # WM_NCHITTEST
                    rect = wintypes.RECT()
                    if ctypes.windll.user32.GetWindowRect(wintypes.HWND(msg.hWnd), ctypes.byref(rect)):
                        x = ctypes.c_short(msg.lParam & 0xFFFF).value
                        y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                        margin = int(round(8 * (self.devicePixelRatioF() or 1.0)))
                        left = rect.left <= x < rect.left + margin
                        right = rect.right - margin < x <= rect.right
                        top = rect.top <= y < rect.top + margin
                        bottom = rect.bottom - margin < y <= rect.bottom
                        if top and left:
                            return True, 13  # HTTOPLEFT
                        if top and right:
                            return True, 14  # HTTOPRIGHT
                        if bottom and left:
                            return True, 16  # HTBOTTOMLEFT
                        if bottom and right:
                            return True, 17  # HTBOTTOMRIGHT
                        if left:
                            return True, 10  # HTLEFT
                        if right:
                            return True, 11  # HTRIGHT
                        if top:
                            return True, 12  # HTTOP
                        if bottom:
                            return True, 15  # HTBOTTOM
            except Exception:
                pass
        return super().nativeEvent(event_type, message)

    def _sync_window_region(self):
        maximized = self.isMaximized()
        if hasattr(self, "root") and self.root.rounded == maximized:
            self.root.rounded = not maximized
            self.root.update()
        if maximized:
            update_round_region(int(self.winId()), self.width(), self.height(), 0)
        else:
            dpr = self.devicePixelRatioF() or 1.0
            update_round_region(
                int(self.winId()),
                int(round(self.width() * dpr)),
                int(round(self.height() * dpr)),
                int(round(22 * dpr)),
            )

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self._sync_window_region()

    def showEvent(self, event):
        super().showEvent(event)
        hwnd = int(self.winId())
        enable_taskbar_minimize(hwnd)
        apply_window_effects(hwnd, self.dark_mode)
        self._sync_window_region()
        if hasattr(self, "toast"):
            self.toast._reposition()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync_window_region()
        if hasattr(self, "toast"):
            self.toast._reposition()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            # Allow dragging from the top bar region or sidebar top area
            if pos.y() <= 72:
                self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            if not self.isMaximized():
                self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().toPoint().y() <= 56:
            self._toggle_maximize()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def _stop_window_anim(self):
        if self._anim_group is not None:
            self._anim_group.stop()
            self._anim_group.deleteLater()
            self._anim_group = None

    def _minimize_animated(self):
        if not self._integrations or self.isMaximized() or self._anim_group is not None:
            self.showMinimized()
            return
        start_geo = self.geometry()
        self._saved_geometry = QRect(start_geo)
        screen = self.screen().availableGeometry() if self.screen() else start_geo
        tw = max(int(start_geo.width() * 0.56), 320)
        th = max(int(start_geo.height() * 0.56), 200)
        tx = start_geo.center().x() - tw // 2
        ty = min(screen.bottom() - th + 60, start_geo.bottom())
        end_geo = QRect(tx, ty, tw, th)

        geo_anim = QPropertyAnimation(self, b"geometry")
        geo_anim.setDuration(210)
        geo_anim.setStartValue(start_geo)
        geo_anim.setEndValue(end_geo)
        geo_anim.setEasingCurve(QEasingCurve.Type.InCubic)

        fade_anim = QPropertyAnimation(self, b"windowOpacity")
        fade_anim.setDuration(200)
        fade_anim.setStartValue(1.0)
        fade_anim.setEndValue(0.0)
        fade_anim.setEasingCurve(QEasingCurve.Type.InQuad)

        group = QParallelAnimationGroup(self)
        group.addAnimation(geo_anim)
        group.addAnimation(fade_anim)

        def finish():
            self._anim_group = None
            self.showMinimized()
            if self._saved_geometry is not None:
                self.setGeometry(self._saved_geometry)
            self.setWindowOpacity(1.0)

        group.finished.connect(finish)
        self._anim_group = group
        group.start()

    def _toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
            self.root.rounded = True
        else:
            self.showMaximized()
            self.root.rounded = False
        self.root.update()

    def _handle_escape(self):
        if self.search.text():
            self.search.clear()
        elif self.tray:
            self.hide()

    # ---- Tray & Theme ----
    def _build_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip("DeskNest · 桌屿")
        self.tray_menu = make_glass_menu(self)
        self.tray_menu.addAction("打开 DeskNest", self._show_window)
        self.tray_menu.addAction("扫描桌面", self._scan_desktop)
        self.tray_menu.addSeparator()
        self.tray_menu.addAction("退出", self._quit)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(
            lambda reason: self._show_window()
            if reason in (
                QSystemTrayIcon.ActivationReason.Trigger,
                QSystemTrayIcon.ActivationReason.DoubleClick,
            )
            else None
        )
        self.tray.show()

    def _update_ui_icons(self):
        icon_color = "#D5DBE6" if self.dark_mode else "#3C4250"
        muted_color = "#9AA3B5" if self.dark_mode else "#767C88"
        self.search_icon.setPixmap(svg_pixmap("search", muted_color, size=14))
        if hasattr(self, "search_clear_btn"):
            self.search_clear_btn.setIcon(svg_icon("win_close", muted_color, size=10, stroke_width=1.6))
            self.search_clear_btn.setIconSize(QSize(10, 10))
            hover_bg = "rgba(255,255,255,0.14)" if self.dark_mode else "rgba(0,0,0,0.08)"
            self.search_clear_btn.setStyleSheet(
                f"QPushButton#search_clear {{ background: transparent; border: none; border-radius: 10px; padding: 0; }}"
                f"QPushButton#search_clear:hover {{ background: {hover_bg}; }}"
            )
        self.add_cat_button.setIcon(svg_icon("plus", muted_color, size=14))
        self.add_cat_button.setIconSize(QSize(14, 14))
        self.footer_settings_btn.setIcon(svg_icon("settings", muted_color, size=16))
        self.footer_settings_btn.setIconSize(QSize(16, 16))
        self.footer_theme_btn.setIcon(svg_icon("sun" if self.dark_mode else "moon", muted_color, size=16))
        self.footer_theme_btn.setIconSize(QSize(16, 16))
        self.win_min_btn.setIcon(svg_icon("win_min", icon_color, size=13, stroke_width=1.4))
        self.win_min_btn.setIconSize(QSize(13, 13))
        self.win_max_btn.setIcon(svg_icon("win_max", icon_color, size=12, stroke_width=1.4))
        self.win_max_btn.setIconSize(QSize(12, 12))
        self.win_close_btn.setIcon(svg_icon("win_close", icon_color, size=13, stroke_width=1.4))
        self.win_close_btn.setIconSize(QSize(13, 13))

    def _apply_theme(self):
        self.dark_mode = self.database.setting("theme", "light") == "dark"
        QApplication.instance().setStyleSheet(stylesheet(self.dark_mode))
        self.item_list.setProperty("dark", self.dark_mode)
        self.item_list.viewport().update()
        self.categories.set_dark(self.dark_mode)
        self.empty.set_dark(self.dark_mode)
        self.root.set_background(self.database.setting("background", ""), self.dark_mode)
        self.root.set_opacity(self._background_opacity())
        self._update_ui_icons()
        try:
            pixels = int(self.database.setting("icon_size", "48"))
        except ValueError:
            pixels = 48
        self.item_list.set_icon_size(min(80, max(32, pixels)))
        apply_window_effects(int(self.winId()), self.dark_mode)

    def _background_opacity(self) -> int:
        try:
            return max(15, min(100, int(self.database.setting("background_opacity", "60"))))
        except (TypeError, ValueError):
            return 60

    def _toggle_theme(self):
        self.database.set_setting("theme", "light" if self.dark_mode else "dark")
        self._apply_theme()

    # ---- Refresh & Filtering ----
    def refresh(self):
        if self.current_category_id and not self.database.category(self.current_category_id):
            self.current_category_id = None
            if self.current_view == "category":
                self.current_view = "all"

        all_items = self.database.items()
        counts: dict[int, int] = {}
        fav_count = 0
        for item in all_items:
            if item.category_id is not None:
                counts[item.category_id] = counts.get(item.category_id, 0) + 1
            if item.is_favorite:
                fav_count += 1

        self.categories.blockSignals(True)
        self.categories.clear()

        row_all = QListWidgetItem("全部项目")
        row_all.setData(ROLE, 0)
        row_all.setData(COUNT_ROLE, len(all_items))
        row_all.setFlags(row_all.flags() & ~Qt.ItemFlag.ItemIsDragEnabled)
        self.categories.addItem(row_all)

        row_fav = QListWidgetItem("收藏")
        row_fav.setData(ROLE, FAVORITES_ID)
        row_fav.setData(COUNT_ROLE, fav_count)
        row_fav.setFlags(row_fav.flags() & ~Qt.ItemFlag.ItemIsDragEnabled)
        self.categories.addItem(row_fav)

        selected = 0
        if self.current_view == "favorites":
            selected = 1
        for index, category in enumerate(self.database.categories(), 2):
            row = QListWidgetItem(category.name)
            row.setData(ROLE, category.id)
            row.setData(COUNT_ROLE, counts.get(category.id, 0))
            self.categories.addItem(row)
            if self.current_view == "category" and category.id == self.current_category_id:
                selected = index
        self.categories.setCurrentRow(selected)
        self.categories.blockSignals(False)

        self._refresh_items()
        label = self.database.undo_label()
        self.undo_action.setEnabled(bool(label))
        self.undo_action.setText("撤销：" + label if label else "暂无可撤销操作")

    def _filter_changed(self, kind: str):
        self.type_filter = kind
        self._refresh_items()

    def _on_search_changed(self, text: str = ""):
        if hasattr(self, "search_clear_btn"):
            self.search_clear_btn.setVisible(bool(text))
        self._refresh_items()

    def _refresh_items(self):
        query = self.search.text().strip()
        if query:
            items = self.database.items(None, query)
        elif self.current_view == "favorites":
            items = [i for i in self.database.items() if i.is_favorite]
        elif self.current_view == "category" and self.current_category_id:
            items = self.database.items(self.current_category_id)
        else:
            items = self.database.items()

        if self.type_filter != "all":
            items = [i for i in items if i.item_type == self.type_filter]

        self.item_list.clear()
        for item in items:
            row = QListWidgetItem(item.name)
            row.setData(ROLE, item.id)
            row.setData(META_ROLE, (item.is_pinned, item.is_favorite, TYPES.get(item.item_type, "文件")))
            if item.path not in self._icon_cache:
                self._icon_cache[item.path] = load_hd_icon(item.path, self.icons)
            row.setIcon(self._icon_cache[item.path])
            self.item_list.addItem(row)

        if query:
            title = "搜索结果"
        elif self.current_view == "favorites":
            title = "收藏"
        elif self.current_view == "category" and self.current_category_id:
            cat = self.database.category(self.current_category_id)
            title = cat.name if cat else "全部项目"
        else:
            title = "全部项目"
        self.section_title.setText(title)
        self.count_label.setText(f"{len(items)} 个项目")
        self.empty.setText(
            "没有找到匹配的项目\n试试其他关键词，或直接拖入桌面图标添加。"
            if query
            else "将桌面图标拖到这里\n支持快捷方式、文件和文件夹，原文件保留在桌面。\n也可以点击右上角「扫描桌面」。"
        )
        self.empty.setVisible(not items)
        self.item_list.setVisible(bool(items))
        self.item_list.setDragEnabled(not query and self.type_filter == "all")

    def _category_changed(self):
        row = self.categories.currentItem()
        if not row:
            return
        data = int(row.data(ROLE) or 0)
        if data == FAVORITES_ID:
            self.current_view = "favorites"
            self.current_category_id = None
        elif data > 0:
            self.current_view = "category"
            self.current_category_id = data
        else:
            self.current_view = "all"
            self.current_category_id = None
        if self.search.text():
            self.search.clear()
            return
        self._refresh_items()

    # ---- Mutations ----
    def _mutate(self, callback, success="已保存"):
        try:
            result = callback()
            self.refresh()
            self._notify(success, 4000)
            return result
        except Exception as error:
            self._show_error("操作失败", error)

    def _create_category(self):
        dialog = CategoryNameDialog("新建分区", "", "创建", show_suggestions=True, dark=self.dark_mode, parent=self)
        if dialog.exec() == dialog.DialogCode.Accepted:
            category = self._mutate(lambda: self.database.create_category(dialog.category_name()))
            if category:
                self.current_view = "category"
                self.current_category_id = category.id
                self.refresh()

    def _category_context_menu(self, position):
        row = self.categories.itemAt(position)
        cat_id = int(row.data(ROLE) or 0) if row else 0
        row_idx = self.categories.row(row) if row else -1
        if row_idx >= 0:
            self.categories.setCurrentRow(row_idx)
        self.categories.set_menu_state(row_idx, True)
        self._show_category_menu_at(cat_id, self.categories.viewport().mapToGlobal(position))

    def _show_category_menu_at(self, cat_id: int, global_pos: QPoint):
        menu = make_glass_menu(self)
        new_action = menu.addAction("新建分区")
        rename_action = None
        delete_action = None
        if cat_id > 0:
            menu.addSeparator()
            rename_action = menu.addAction("重命名分区")
            delete_action = menu.addAction("删除分区")
        menu.adjustSize()
        try:
            chosen = menu.exec(global_pos)
        finally:
            self.categories.set_menu_state(-1, False)
        if chosen == new_action:
            self._create_category()
        elif chosen and chosen == rename_action:
            category = self.database.category(cat_id)
            if category:
                dialog = CategoryNameDialog("重命名分区", category.name, "保存", show_suggestions=False, dark=self.dark_mode, parent=self)
                if dialog.exec() == dialog.DialogCode.Accepted:
                    self._mutate(lambda: self.database.rename_category(category.id, dialog.category_name()))
        elif chosen and chosen == delete_action:
            category = self.database.category(cat_id)
            if category:
                dialog = ConfirmDialog(
                    "删除分区",
                    f"确定删除「{category.name}」？里面的项目将移至第一个保留的分区，可按 Ctrl+Z 撤销。",
                    confirm_text="删除",
                    danger=True,
                    dark=self.dark_mode,
                    parent=self,
                )
                if dialog.exec() == dialog.DialogCode.Accepted:
                    self._mutate(lambda: self.database.delete_category(category.id))

    def _reorder_categories(self, source, target):
        ids = [c.id for c in self.database.categories()]
        if source == target or source not in ids or target not in ids:
            return
        ids.remove(source)
        ids.insert(ids.index(target), source)
        self._mutate(lambda: self.database.reorder_categories(ids))

    def _reorder_items(self, source, target):
        if self.search.text().strip():
            return
        ids = [self.item_list.item(i).data(ROLE) for i in range(self.item_list.count())]
        if source not in ids or source == target:
            return
        ids.remove(source)
        ids.insert(ids.index(target) if target in ids else len(ids), source)
        self._mutate(lambda: self.database.reorder_items(ids), "顺序已保存")

    # ---- Scan & Import ----
    def _scan_desktop(self):
        if not self.isVisible() or self.isMinimized():
            self._show_window()
        else:
            self.raise_()
            self.activateWindow()
        if self._scan_worker and self._scan_worker.isRunning():
            return
        self.scan_button.setEnabled(False)
        self._notify("正在扫描桌面…", 0)
        self._scan_worker = ScanWorker(self)
        self._scan_worker.resultReady.connect(self._scan_ready)
        self._scan_worker.failed.connect(lambda text: self._show_error("扫描失败", OSError(text)))
        self._scan_worker.finished.connect(lambda: self.scan_button.setEnabled(True))
        self._scan_worker.start()

    def _scan_ready(self, found, warnings):
        known = {os.path.normcase(i.path) for i in self.database.items()}
        found = [i for i in found if os.path.normcase(i.path) not in known]
        if warnings:
            QMessageBox.warning(self, "部分目录无法读取", "\n".join(warnings))
        if not found:
            self._notify("扫描完成，没有发现未收纳的项目", 4500)
            return
        dialog = ScanDialog(found, self.database.categories(), self, dark=self.dark_mode)
        if self.current_category_id:
            dialog.category.setCurrentIndex(dialog.category.findData(self.current_category_id))
        if dialog.exec() == dialog.DialogCode.Accepted:
            self._mutate(
                lambda: self.database.add_items(dialog.selected_items(), dialog.selected_category_id()),
                "已收纳所选项目，原始文件保留在桌面",
            )

    def _queue_file_import(self, paths, category_id=None):
        target = self.current_category_id if category_id is None else category_id
        QTimer.singleShot(0, lambda: self._import_paths(paths, target))

    def _import_paths(self, paths, category_id):
        try:
            category = self.database.category(category_id) if category_id else self.database.categories()[0]
            if category is None:
                raise ValueError("目标分区已不存在，请重新拖入。")
            items, errors = [], []
            for raw_path in paths:
                try:
                    path = Path(raw_path).absolute()
                    path.stat()
                    items.append(DesktopScanner.from_path(path))
                except (OSError, ValueError) as error:
                    errors.append(f"{raw_path}: {error}")
            existing_by_path = {os.path.normcase(i.path): i for i in self.database.items()}
            category_names = {c.id: c.name for c in self.database.categories()}
            dup_entries = []
            seen_dups = set()
            for item in items:
                key = os.path.normcase(item.path)
                if key in existing_by_path and key not in seen_dups:
                    seen_dups.add(key)
                    existing = existing_by_path[key]
                    cat_name = category_names.get(existing.category_id, "未分类")
                    short_name = existing.name if len(existing.name) <= 22 else existing.name[:21] + "…"
                    dup_entries.append((short_name, cat_name))
            added = self.database.add_items(items, category.id)
            duplicates = len(items) - added
            if added:
                self.current_view = "category"
                self.current_category_id = category.id
                self.search.clear()
            self.refresh()
            parts = [f"已收纳 {added} 个项目到「{category.name}」"]
            if duplicates:
                parts.append(f"{duplicates} 个已存在，保留原分类")
            if errors:
                parts.append(f"{len(errors)} 个无法读取")
            parts.append("原文件保留，可按 Ctrl+Z 撤销" if added else "原文件保留")
            self._notify(" · ".join(parts), 7000)
            if dup_entries:
                if len(dup_entries) == 1:
                    name, cat_name = dup_entries[0]
                    toast_msg = f"已存在：「{name}」已在「{cat_name}」分区"
                elif len(dup_entries) == 2:
                    details = " · ".join(f"「{n}」在「{c}」" for n, c in dup_entries)
                    toast_msg = f"已存在：{details}"
                else:
                    details = "、".join(f"「{n}」在「{c}」" for n, c in dup_entries[:2])
                    toast_msg = f"已存在 {len(dup_entries)} 项：{details} 等"
                if added:
                    toast_msg = f"已新收纳 {added} 项 · {toast_msg}"
                self._toast(toast_msg, 5500)
            if errors:
                logging.warning("Some dropped paths could not be imported: %s", errors)
                detail = "\n".join(errors[:5])
                if len(errors) > 5:
                    detail += f"\n另有 {len(errors) - 5} 个项目无法读取，详见日志。"
                QMessageBox.warning(
                    self,
                    "部分项目未收纳",
                    "以下项目不存在或无法读取，原文件未改动：\n\n" + detail,
                )
        except Exception as error:
            self._show_error("拖入收纳失败", error)

    # ---- Item Actions ----
    def _select_all_items(self):
        if self.search.hasFocus() or not self.item_list.isVisible():
            return
        self.item_list.setFocus()
        self.item_list.selectAll()

    def _delete_selected_items_shortcut(self):
        if self.search.hasFocus():
            return
        self._delete_selected_items()

    def _on_item_clicked(self, row):
        if getattr(self.item_list, "_modifier_select", False) or len(self.item_list.selectedItems()) > 1:
            return
        self._launch_item(row.data(ROLE))

    def _delete_selected_items(self):
        ids = self.item_list.selected_item_ids()
        if not ids:
            return
        if len(ids) == 1:
            self._mutate(lambda: self.database.delete_item(ids[0]), "已移除引用，可按 Ctrl+Z 撤销")
            return
        dialog = ConfirmDialog(
            "批量移除引用",
            f"确定从 DeskNest 中移除所选的 {len(ids)} 项引用吗？\n原始文件仍保留在桌面，可按 Ctrl+Z 撤销。",
            confirm_text="移除引用",
            danger=True,
            dark=self.dark_mode,
            parent=self,
        )
        if dialog.exec() == dialog.DialogCode.Accepted:
            self._mutate(lambda: self.database.delete_items(ids), f"已移除 {len(ids)} 项引用，可按 Ctrl+Z 撤销")

    def _launch_item(self, item_id):
        item = self.database.item(item_id)
        if item:
            try:
                self.launcher.launch(item)
                self._notify(f"已启动：{item.name}", 3000)
                if hasattr(self, "item_list"):
                    self.item_list.clearSelection()
                    self.item_list.setCurrentRow(-1)
                    self.item_list.setProperty("hover_row", -1)
                    self.item_list.viewport().update()
            except Exception as error:
                self._show_error("无法启动", error)

    def _move_item(self, item_id, category_id):
        self._mutate(lambda: self.database.update_item_category(item_id, category_id), "已移入分区")

    def _context_menu(self, position):
        row = self.item_list.itemAt(position)
        if not row or not self.item_list.is_on_card(position):
            return
        self._show_item_menu_at(int(row.data(ROLE)), self.item_list.viewport().mapToGlobal(position))

    def _show_item_menu_at(self, item_id: int, global_pos: QPoint):
        selected_ids = self.item_list.selected_item_ids()
        if len(selected_ids) > 1 and item_id in selected_ids:
            menu = make_glass_menu(self)
            remove_from_cat = (
                menu.addAction(f"移出当前分区 ({len(selected_ids)} 项)")
                if self.current_view == "category"
                else None
            )
            remove = menu.addAction(f"移除引用 ({len(selected_ids)} 项)")
            chosen = menu.exec(global_pos)
            if remove_from_cat is not None and chosen == remove_from_cat:
                self._mutate(
                    lambda: self.database.remove_items_from_category(selected_ids),
                    f"已将 {len(selected_ids)} 项移出当前分区",
                )
            elif chosen == remove:
                self._delete_selected_items()
            return

        item = self.database.item(item_id)
        if not item:
            return
        menu = make_glass_menu(self)
        launch = menu.addAction("启动")
        favorite = menu.addAction("取消收藏" if item.is_favorite else "收藏")
        pin = menu.addAction("取消置顶" if item.is_pinned else "置顶")
        moves = menu.addMenu("移至分区")
        mapping = {moves.addAction(c.name): c.id for c in self.database.categories()}
        reveal = menu.addAction("打开所在位置")
        menu.addSeparator()
        remove_from_cat = (
            menu.addAction("移出当前分区")
            if self.current_view == "category" and item.category_id is not None
            else None
        )
        remove = menu.addAction("移除引用")
        chosen = menu.exec(global_pos)
        if chosen == launch:
            self._launch_item(item.id)
        elif chosen == favorite:
            self._mutate(lambda: self.database.update_item_flags(item.id, favorite=not item.is_favorite))
        elif chosen == pin:
            self._mutate(lambda: self.database.update_item_flags(item.id, pinned=not item.is_pinned))
        elif chosen in mapping:
            self._move_item(item.id, mapping[chosen])
        elif chosen == reveal:
            try:
                self.launcher.reveal(item)
            except Exception as error:
                self._show_error("打开位置失败", error)
        elif remove_from_cat is not None and chosen == remove_from_cat:
            self._mutate(lambda: self.database.remove_item_from_category(item.id), "已移出当前分区，仍保留在「全部项目」中")
        elif chosen == remove:
            self._mutate(lambda: self.database.delete_item(item.id), "已移除引用，可按 Ctrl+Z 撤销")

    def _undo(self):
        self._mutate(self.database.undo, "已撤销上次操作")

    # ---- Settings & Backup Menus ----
    def _backup_menu(self):
        menu = make_glass_menu(self)
        backup = menu.addAction("立即备份")
        export = menu.addAction("导出备份…")
        menu.addSeparator()
        restore = menu.addAction("恢复本地备份…")
        import_backup = menu.addAction("从文件恢复…")
        pos = self.footer_backup_btn.mapToGlobal(QPoint(0, -menu.sizeHint().height()))
        chosen = menu.exec(pos)
        try:
            if chosen == backup:
                self._notify("备份已保存：" + Path(self.backups.create_backup()).name, 5000)
            elif chosen == export:
                path, _ = QFileDialog.getSaveFileName(self, "导出备份", "DeskNest-backup.db", "DeskNest 备份 (*.db)")
                if path:
                    self.database.backup_to(path)
                    self._notify("备份已导出", 4000)
            elif chosen == restore:
                dialog = RestoreDialog(self.backups.list_backups(), self)
                if dialog.exec() == dialog.DialogCode.Accepted:
                    self._restore(dialog.selected_backup())
            elif chosen == import_backup:
                path, _ = QFileDialog.getOpenFileName(self, "选择备份", "", "DeskNest 备份 (*.db)")
                if path:
                    dialog = RestoreDialog([Path(path)], self)
                    if dialog.exec() == dialog.DialogCode.Accepted:
                        self._restore(Path(path))
        except Exception as error:
            self._show_error("备份操作失败", error)

    def _settings_menu_from_footer(self):
        self._open_settings_menu(self.footer_settings_btn, above=True)

    def _open_settings_menu(self, anchor, above: bool = False):
        menu = make_glass_menu(self)
        theme = menu.addAction("切换到浅色外观" if self.dark_mode else "切换到深色外观")
        size_menu = menu.addMenu("图标大小")
        sizes = {size_menu.addAction(label): size for label, size in (("紧凑", 36), ("标准", 48), ("大图标", 64))}
        opacity_action = menu.addAction(f"背景透明度（{self._background_opacity()}%）…")
        background = menu.addAction("选择背景图片…")
        clear_bg = menu.addAction("使用默认玻璃背景")
        startup = menu.addAction("开机启动")
        startup.setCheckable(True)
        startup.setChecked(is_startup_enabled())
        menu.addSeparator()
        menu.addAction(self.undo_action)
        backup = menu.addAction("立即备份")
        export = menu.addAction("导出备份…")
        restore = menu.addAction("恢复本地备份…")
        import_backup = menu.addAction("从文件恢复…")
        menu.addSeparator()
        quit_action = menu.addAction("退出 DeskNest")
        if above:
            pos = anchor.mapToGlobal(QPoint(0, -menu.sizeHint().height()))
        else:
            pos = anchor.mapToGlobal(anchor.rect().bottomLeft())
        chosen = menu.exec(pos)
        try:
            if chosen == theme:
                self.database.set_setting("theme", "light" if self.dark_mode else "dark")
            elif chosen in sizes:
                self.database.set_setting("icon_size", str(sizes[chosen]))
            elif chosen == opacity_action:
                current = self._background_opacity()
                dialog = OpacityDialog(current, dark=self.dark_mode, parent=self)
                dialog.changed.connect(self.root.set_opacity)
                if dialog.exec() == dialog.DialogCode.Accepted:
                    self.database.set_setting("background_opacity", str(dialog.value()))
                else:
                    self.root.set_opacity(current)
            elif chosen == background:
                path, _ = QFileDialog.getOpenFileName(self, "选择背景", "", "图片 (*.png *.jpg *.jpeg *.bmp)")
                if path:
                    if QPixmap(path).isNull():
                        raise ValueError("图片无法读取。")
                    target = self.database.path.parent / ("background" + Path(path).suffix.lower())
                    if Path(path).resolve() != target.resolve():
                        shutil.copy2(path, target)
                    self.database.set_setting("background", str(target))
            elif chosen == clear_bg:
                self.database.set_setting("background", "")
            elif chosen == startup:
                set_startup_enabled(startup.isChecked())
            elif chosen == backup:
                self._notify("备份已保存：" + Path(self.backups.create_backup()).name, 5000)
            elif chosen == export:
                path, _ = QFileDialog.getSaveFileName(self, "导出备份", "DeskNest-backup.db", "DeskNest 备份 (*.db)")
                if path:
                    self.database.backup_to(path)
                    self._notify("备份已导出", 4000)
            elif chosen == restore:
                dialog = RestoreDialog(self.backups.list_backups(), self)
                if dialog.exec() == dialog.DialogCode.Accepted:
                    self._restore(dialog.selected_backup())
            elif chosen == import_backup:
                path, _ = QFileDialog.getOpenFileName(self, "选择备份", "", "DeskNest 备份 (*.db)")
                if path:
                    dialog = RestoreDialog([Path(path)], self)
                    if dialog.exec() == dialog.DialogCode.Accepted:
                        self._restore(Path(path))
            elif chosen == quit_action:
                self._quit()
                return
            self._apply_theme()
        except Exception as error:
            self._show_error("设置失败", error)

    def _restore(self, path):
        self.backups.restore(path)
        self.current_view = "all"
        self.current_category_id = None
        self._icon_cache.clear()
        self.search.clear()
        self.refresh()
        self._apply_theme()
        self._notify("已恢复，恢复前的状态已自动备份", 6000)

    def _desktop_changed(self):
        self._icon_cache.clear()
        self._notify("桌面内容有变化，点击「扫描桌面」查看新增项目", 6000)

    def _toggle_window(self):
        if self.isVisible() and self.isActiveWindow():
            self.hide()
        else:
            self._show_window()

    def _show_window(self):
        was_hidden = not self.isVisible() or self.isMinimized()
        self._stop_window_anim()
        self.setWindowOpacity(1.0)
        if was_hidden:
            if self._saved_geometry is not None and not self.isMaximized():
                self.setGeometry(self._saved_geometry)
            self.showNormal()
            self._sync_window_region()
        self.raise_()
        self.activateWindow()
        if was_hidden and self._integrations and not self.isMaximized():
            end_geo = self.geometry()
            sw = max(int(end_geo.width() * 0.86), 400)
            sh = max(int(end_geo.height() * 0.86), 260)
            sx = end_geo.center().x() - sw // 2
            sy = end_geo.center().y() - sh // 2 + 28
            self.setWindowOpacity(0.0)
            geo_anim = QPropertyAnimation(self, b"geometry")
            geo_anim.setDuration(200)
            geo_anim.setStartValue(QRect(sx, sy, sw, sh))
            geo_anim.setEndValue(end_geo)
            geo_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            fade_anim = QPropertyAnimation(self, b"windowOpacity")
            fade_anim.setDuration(190)
            fade_anim.setStartValue(0.0)
            fade_anim.setEndValue(1.0)
            fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            group = QParallelAnimationGroup(self)
            group.addAnimation(geo_anim)
            group.addAnimation(fade_anim)
            group.finished.connect(lambda: setattr(self, "_anim_group", None))
            self._anim_group = group
            group.start()

    def _quit(self):
        self._allow_close = True
        self.close()

    def closeEvent(self, event: QCloseEvent):
        if not self._allow_close and self.tray:
            self.hide()
            event.ignore()
            return
        if self._scan_worker and self._scan_worker.isRunning():
            self._notify("请等待扫描完成后退出", 4000)
            self._allow_close = False
            event.ignore()
            return
        if self.hotkey:
            self.hotkey.close()
        if self.tray:
            self.tray.hide()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        self.database.close()
        event.accept()
        QApplication.instance().quit()

    def _show_error(self, title, error):
        logging.error("%s: %s", title, error, exc_info=True)
        detail = "名称已存在，请使用其他名称。" if "UNIQUE constraint" in str(error) else str(error)
        QMessageBox.warning(self, title, detail)
