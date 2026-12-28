from __future__ import annotations

import configparser
import ctypes
from ctypes import wintypes
import logging
import os
from pathlib import Path
import sys

from PySide6.QtCore import QFileInfo
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtWidgets import QFileIconProvider


def _extract_hicon_256(icon_file: str, icon_index: int = 0) -> QIcon | None:
    if sys.platform != "win32" or not icon_file:
        return None
    expanded = os.path.expandvars(icon_file.strip().strip('"'))
    target = Path(expanded)
    if not target.exists():
        return None
    native_path = str(target)
    try:
        user32 = ctypes.windll.user32
        user32.PrivateExtractIconsW.argtypes = [
            wintypes.LPCWSTR,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.POINTER(wintypes.HICON),
            ctypes.POINTER(wintypes.UINT),
            wintypes.UINT,
            wintypes.UINT,
        ]
        user32.PrivateExtractIconsW.restype = wintypes.UINT
        user32.DestroyIcon.argtypes = [wintypes.HICON]
        user32.DestroyIcon.restype = wintypes.BOOL

        for size in (256, 128, 64, 48):
            hicon = (wintypes.HICON * 1)()
            icon_id = (wintypes.UINT * 1)()
            count = user32.PrivateExtractIconsW(native_path, icon_index, size, size, hicon, icon_id, 1, 0)
            if count > 0 and hicon[0]:
                try:
                    img = QImage.fromHICON(hicon[0])
                    if not img.isNull() and img.width() >= 32:
                        return QIcon(QPixmap.fromImage(img))
                finally:
                    user32.DestroyIcon(hicon[0])
    except Exception as error:
        logging.warning("HD icon extraction failed for %s: %s", native_path, error)
    return None


def _resolve_lnk_icon_candidates(lnk_path: str) -> list[tuple[str, int]]:
    """Return ordered (icon_file, icon_index) candidates for a Windows .lnk shortcut."""
    candidates: list[tuple[str, int]] = []
    # 1) Custom IconLocation (e.g. shortcuts pointing to a dedicated .ico or .dll)
    try:
        import pythoncom
        from win32com.shell import shell

        pythoncom.CoInitialize()
        try:
            link = pythoncom.CoCreateInstance(
                shell.CLSID_ShellLink,
                None,
                pythoncom.CLSCTX_INPROC_SERVER,
                shell.IID_IShellLink,
            )
            persist = link.QueryInterface(pythoncom.IID_IPersistFile)
            persist.Load(lnk_path, 0)  # STGM_READ
            icon_loc, icon_idx = link.GetIconLocation()
            if icon_loc:
                expanded = os.path.expandvars(icon_loc.strip().strip('"'))
                if Path(expanded).exists():
                    candidates.append((expanded, int(icon_idx or 0)))
        finally:
            pythoncom.CoUninitialize()
    except Exception as error:
        logging.warning("Shortcut IconLocation lookup failed for %s: %s", lnk_path, error)

    # 2) Qt C++ symLinkTarget() — rock-solid in both source and frozen PyInstaller builds.
    try:
        target = QFileInfo(lnk_path).symLinkTarget()
        if target:
            native = str(Path(target))
            if Path(native).exists():
                candidates.append((native, 0))
    except Exception as error:
        logging.warning("Shortcut symLinkTarget failed for %s: %s", lnk_path, error)

    return candidates


def _resolve_url_icon_source(url_path: str) -> tuple[str, int] | None:
    """Read IconFile / IconIndex from a Windows .url internet shortcut."""
    try:
        parser = configparser.ConfigParser(interpolation=None)
        parser.read(url_path, encoding="utf-8-sig")
        if parser.has_section("InternetShortcut"):
            icon_file = parser.get("InternetShortcut", "IconFile", fallback="").strip()
            icon_idx = parser.getint("InternetShortcut", "IconIndex", fallback=0)
            if icon_file:
                expanded = os.path.expandvars(icon_file.strip('"'))
                if Path(expanded).exists():
                    return expanded, icon_idx
    except Exception:
        return None
    return None


def load_hd_icon(path: str, fallback_provider: QFileIconProvider) -> QIcon:
    """Universally load a crisp 256x256 icon on Windows without shortcut arrow overlay."""
    if sys.platform == "win32":
        p = Path(path)
        suffix = p.suffix.lower()
        if suffix == ".lnk" and p.exists():
            for icon_file, icon_idx in _resolve_lnk_icon_candidates(str(p)):
                icon = _extract_hicon_256(icon_file, icon_idx)
                if icon is not None:
                    return icon
        elif suffix == ".url" and p.exists():
            src = _resolve_url_icon_source(str(p))
            if src:
                icon = _extract_hicon_256(src[0], src[1])
                if icon is not None:
                    return icon
        elif suffix in (".exe", ".ico", ".dll") and p.exists():
            icon = _extract_hicon_256(str(p), 0)
            if icon is not None:
                return icon
    return fallback_provider.icon(QFileInfo(path))
