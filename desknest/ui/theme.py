from __future__ import annotations


LIGHT_THEME = """
QWidget {
    font-family: 'Microsoft YaHei UI', 'Segoe UI', sans-serif;
    font-size: 13px;
    color: #1D1D1F;
}
QDialog {
    background: #F5F6FA;
    color: #1D1D1F;
}
QMainWindow {
    background: transparent;
}
QFrame#sidebar {
    background: rgba(255, 255, 255, 168);
    border: 1px solid rgba(255, 255, 255, 210);
    border-radius: 18px;
}
QLabel#brand {
    font-size: 15px;
    font-weight: 700;
    color: #1D1D1F;
    background: transparent;
}
QLabel#section_title {
    font-size: 24px;
    font-weight: 700;
    color: #1D1D1F;
    background: transparent;
}
QLabel#sidebar_heading {
    font-size: 11px;
    font-weight: 600;
    color: #7E8594;
    padding-left: 8px;
    background: transparent;
}
QLabel#muted {
    color: #767C88;
    font-size: 12px;
    background: transparent;
}
QFrame#search_box {
    background: rgba(255, 255, 255, 155);
    border: 1px solid rgba(20, 28, 45, 20);
    border-radius: 17px;
}
QFrame#search_box:focus-within {
    background: rgba(255, 255, 255, 225);
    border: 1px solid rgba(0, 122, 255, 120);
}
QLineEdit#search {
    background: transparent;
    border: none;
    padding: 0px 4px;
    color: #1D1D1F;
    font-size: 13px;
}
QLabel#keycap {
    background: rgba(20, 28, 45, 14);
    border: 1px solid rgba(20, 28, 45, 16);
    border-radius: 6px;
    color: #6E7480;
    font-size: 10px;
    font-weight: 600;
    padding: 2px 6px;
}
QPushButton {
    background: rgba(255, 255, 255, 155);
    border: 1px solid rgba(20, 28, 45, 18);
    border-radius: 10px;
    padding: 7px 14px;
    color: #1D1D1F;
    font-weight: 500;
}
QPushButton:hover {
    background: rgba(255, 255, 255, 220);
    border: 1px solid rgba(20, 28, 45, 28);
}
QPushButton:pressed {
    background: rgba(235, 238, 246, 220);
}
QPushButton#glass_pill {
    background: rgba(255, 255, 255, 155);
    border: 1px solid rgba(20, 28, 45, 18);
    border-radius: 17px;
    padding: 0px 14px;
    min-height: 34px;
    color: #1D1D1F;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#glass_pill:hover {
    background: rgba(255, 255, 255, 228);
    border: 1px solid rgba(20, 28, 45, 30);
}
QPushButton#glass_circle {
    background: rgba(255, 255, 255, 155);
    border: 1px solid rgba(20, 28, 45, 18);
    border-radius: 17px;
    min-width: 34px;
    max-width: 34px;
    min-height: 34px;
    max-height: 34px;
    padding: 0px;
}
QPushButton#glass_circle:hover {
    background: rgba(255, 255, 255, 228);
}
QPushButton#icon_btn {
    background: transparent;
    border: none;
    border-radius: 9px;
    padding: 6px;
}
QPushButton#icon_btn:hover {
    background: rgba(20, 28, 45, 16);
}
QPushButton#win_btn {
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 0px;
}
QPushButton#win_btn:hover {
    background: rgba(20, 28, 45, 18);
}
QPushButton#win_close_btn {
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 0px;
}
QPushButton#win_close_btn:hover {
    background: #E81123;
}
QFrame#segment_bar {
    background: rgba(20, 28, 45, 13);
    border: 1px solid rgba(255, 255, 255, 120);
    border-radius: 16px;
}
QPushButton#segment_btn {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 12px;
    padding: 0px 14px;
    color: #5E6470;
    font-size: 12px;
    font-weight: 500;
}
QPushButton#segment_btn:hover {
    color: #1D1D1F;
}
QPushButton#segment_btn:checked {
    background: rgba(255, 255, 255, 245);
    border: 1px solid rgba(20, 28, 45, 16);
    color: #1D1D1F;
    font-weight: 600;
}
QListWidget {
    background: transparent;
    border: none;
    outline: none;
}
QListWidget#categories::item {
    border: none;
    padding: 0px;
}
QListWidget#items {
    background: transparent;
}
QScrollBar:vertical {
    width: 6px;
    background: transparent;
    margin: 4px 0;
}
QScrollBar::handle:vertical {
    background: rgba(20, 28, 45, 38);
    border-radius: 3px;
    min-height: 36px;
}
QScrollBar::handle:vertical:hover {
    background: rgba(20, 28, 45, 65);
}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {
    background: none;
    height: 0px;
}
QMenu {
    background: rgba(252, 252, 254, 244);
    border: 1px solid rgba(20, 28, 45, 26);
    border-radius: 12px;
    padding: 6px;
    color: #1D1D1F;
}
QMenu::item {
    padding: 7px 18px 7px 12px;
    border-radius: 7px;
    font-size: 13px;
}
QMenu::item:selected {
    background: rgba(0, 122, 255, 230);
    color: #FFFFFF;
}
QMenu::separator {
    height: 1px;
    background: rgba(20, 28, 45, 18);
    margin: 5px 8px;
}
QToolTip {
    background: rgba(255, 255, 255, 245);
    color: #1D1D1F;
    border: 1px solid rgba(20, 28, 45, 28);
    border-radius: 8px;
    padding: 5px 9px;
    font-size: 12px;
}
QComboBox {
    border: 1px solid rgba(20, 28, 45, 28);
    border-radius: 9px;
    padding: 6px 10px;
    background: #FFFFFF;
    color: #1D1D1F;
}
QLineEdit {
    border: 1px solid rgba(20, 28, 45, 28);
    border-radius: 9px;
    padding: 6px 10px;
    background: #FFFFFF;
    color: #1D1D1F;
}
QLineEdit#search {
    border: none;
    background: transparent;
    padding: 0px 4px;
}
QMessageBox {
    background: #F7F8FC;
}
QStatusBar {
    background: transparent;
    border: none;
}
QLabel#toast {
    background: rgba(255, 255, 255, 235);
    border: 1px solid rgba(20, 28, 45, 24);
    border-radius: 16px;
    color: #1D1D1F;
    font-size: 12px;
    font-weight: 500;
    padding: 7px 16px;
}
"""


DARK_THEME = """
QWidget {
    font-family: 'Microsoft YaHei UI', 'Segoe UI', sans-serif;
    font-size: 13px;
    color: #F2F4F8;
}
QDialog {
    background: #1C2029;
    color: #F2F4F8;
}
QMainWindow {
    background: transparent;
}
QFrame#sidebar {
    background: rgba(24, 29, 39, 178);
    border: 1px solid rgba(255, 255, 255, 26);
    border-radius: 18px;
}
QLabel#brand {
    font-size: 15px;
    font-weight: 700;
    color: #F5F7FB;
    background: transparent;
}
QLabel#section_title {
    font-size: 24px;
    font-weight: 700;
    color: #F5F7FB;
    background: transparent;
}
QLabel#sidebar_heading {
    font-size: 11px;
    font-weight: 600;
    color: #8E97A8;
    padding-left: 8px;
    background: transparent;
}
QLabel#muted {
    color: #9AA3B5;
    font-size: 12px;
    background: transparent;
}
QFrame#search_box {
    background: rgba(255, 255, 255, 18);
    border: 1px solid rgba(255, 255, 255, 28);
    border-radius: 17px;
}
QFrame#search_box:focus-within {
    background: rgba(255, 255, 255, 28);
    border: 1px solid rgba(90, 162, 255, 150);
}
QLineEdit#search {
    background: transparent;
    border: none;
    padding: 0px 4px;
    color: #F5F7FB;
    font-size: 13px;
}
QLabel#keycap {
    background: rgba(255, 255, 255, 16);
    border: 1px solid rgba(255, 255, 255, 26);
    border-radius: 6px;
    color: #AEB7C7;
    font-size: 10px;
    font-weight: 600;
    padding: 2px 6px;
}
QPushButton {
    background: rgba(255, 255, 255, 20);
    border: 1px solid rgba(255, 255, 255, 28);
    border-radius: 10px;
    padding: 7px 14px;
    color: #F2F4F8;
    font-weight: 500;
}
QPushButton:hover {
    background: rgba(255, 255, 255, 34);
    border: 1px solid rgba(255, 255, 255, 44);
}
QPushButton:pressed {
    background: rgba(255, 255, 255, 14);
}
QPushButton#glass_pill {
    background: rgba(255, 255, 255, 20);
    border: 1px solid rgba(255, 255, 255, 32);
    border-radius: 17px;
    padding: 0px 14px;
    min-height: 34px;
    color: #F5F7FB;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#glass_pill:hover {
    background: rgba(255, 255, 255, 36);
    border: 1px solid rgba(255, 255, 255, 52);
}
QPushButton#glass_circle {
    background: rgba(255, 255, 255, 20);
    border: 1px solid rgba(255, 255, 255, 32);
    border-radius: 17px;
    min-width: 34px;
    max-width: 34px;
    min-height: 34px;
    max-height: 34px;
    padding: 0px;
}
QPushButton#glass_circle:hover {
    background: rgba(255, 255, 255, 38);
}
QPushButton#icon_btn {
    background: transparent;
    border: none;
    border-radius: 9px;
    padding: 6px;
}
QPushButton#icon_btn:hover {
    background: rgba(255, 255, 255, 24);
}
QPushButton#win_btn {
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 0px;
}
QPushButton#win_btn:hover {
    background: rgba(255, 255, 255, 26);
}
QPushButton#win_close_btn {
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 0px;
}
QPushButton#win_close_btn:hover {
    background: #E81123;
}
QFrame#segment_bar {
    background: rgba(255, 255, 255, 14);
    border: 1px solid rgba(255, 255, 255, 20);
    border-radius: 16px;
}
QPushButton#segment_btn {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 12px;
    padding: 0px 14px;
    color: #9AA3B5;
    font-size: 12px;
    font-weight: 500;
}
QPushButton#segment_btn:hover {
    color: #F2F4F8;
}
QPushButton#segment_btn:checked {
    background: rgba(255, 255, 255, 42);
    border: 1px solid rgba(255, 255, 255, 28);
    color: #FFFFFF;
    font-weight: 600;
}
QListWidget {
    background: transparent;
    border: none;
    outline: none;
}
QListWidget#categories::item {
    border: none;
    padding: 0px;
}
QListWidget#items {
    background: transparent;
}
QScrollBar:vertical {
    width: 6px;
    background: transparent;
    margin: 4px 0;
}
QScrollBar::handle:vertical {
    background: rgba(255, 255, 255, 45);
    border-radius: 3px;
    min-height: 36px;
}
QScrollBar::handle:vertical:hover {
    background: rgba(255, 255, 255, 80);
}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {
    background: none;
    height: 0px;
}
QMenu {
    background: rgba(34, 39, 50, 246);
    border: 1px solid rgba(255, 255, 255, 34);
    border-radius: 12px;
    padding: 6px;
    color: #F2F4F8;
}
QMenu::item {
    padding: 7px 18px 7px 12px;
    border-radius: 7px;
    font-size: 13px;
}
QMenu::item:selected {
    background: rgba(58, 130, 255, 225);
    color: #FFFFFF;
}
QMenu::separator {
    height: 1px;
    background: rgba(255, 255, 255, 26);
    margin: 5px 8px;
}
QToolTip {
    background: rgba(32, 37, 48, 248);
    color: #F2F4F8;
    border: 1px solid rgba(255, 255, 255, 36);
    border-radius: 8px;
    padding: 5px 9px;
    font-size: 12px;
}
QComboBox {
    border: 1px solid rgba(255, 255, 255, 32);
    border-radius: 9px;
    padding: 6px 10px;
    background: #262C38;
    color: #F2F4F8;
}
QComboBox QAbstractItemView {
    background: #262C38;
    color: #F2F4F8;
    border: 1px solid rgba(255, 255, 255, 32);
    selection-background-color: #3A82FF;
}
QLineEdit {
    border: 1px solid rgba(255, 255, 255, 32);
    border-radius: 9px;
    padding: 6px 10px;
    background: #262C38;
    color: #F2F4F8;
}
QLineEdit#search {
    border: none;
    background: transparent;
    padding: 0px 4px;
}
QMessageBox {
    background: #1E232E;
}
QStatusBar {
    background: transparent;
    border: none;
}
QLabel#toast {
    background: rgba(36, 42, 55, 240);
    border: 1px solid rgba(255, 255, 255, 36);
    border-radius: 16px;
    color: #F5F7FB;
    font-size: 12px;
    font-weight: 500;
    padding: 7px 16px;
}
"""


def stylesheet(dark: bool) -> str:
    return DARK_THEME if dark else LIGHT_THEME
