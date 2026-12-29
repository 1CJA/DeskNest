from __future__ import annotations

import ctypes
from ctypes import wintypes
import sys

# DWMWA constants (Windows 10/11)
_DWMWA_USE_IMMERSIVE_DARK_MODE = 20
_DWMWA_WINDOW_CORNER_PREFERENCE = 33
_DWMWCP_ROUND = 2

# Composition API for strong frosted glass blur on Windows 10 & 11
_WCA_ACCENT_POLICY = 19
_ACCENT_ENABLE_BLURBEHIND = 3

# DWM_BLURBEHIND flags
_DWM_BB_ENABLE = 0x00000001
_DWM_BB_BLURREGION = 0x00000002


class _ACCENT_POLICY(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_uint32),
        ("AnimationId", ctypes.c_int),
    ]


class _WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
    _fields_ = [
        ("Attribute", ctypes.c_int),
        ("Data", ctypes.POINTER(_ACCENT_POLICY)),
        ("SizeOfData", ctypes.c_size_t),
    ]


class _DWM_BLURBEHIND(ctypes.Structure):
    _fields_ = [
        ("dwFlags", wintypes.DWORD),
        ("fEnable", wintypes.BOOL),
        ("hRgnBlur", wintypes.HRGN),
        ("fTransitionOnMaximized", wintypes.BOOL),
    ]


def _setup_win_types():
    gdi32 = ctypes.windll.gdi32
    user32 = ctypes.windll.user32
    dwmapi = ctypes.windll.dwmapi

    gdi32.CreateRoundRectRgn.argtypes = [
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int
    ]
    gdi32.CreateRoundRectRgn.restype = wintypes.HRGN
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteObject.restype = wintypes.BOOL

    user32.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
    user32.SetWindowRgn.restype = ctypes.c_int

    dwmapi.DwmEnableBlurBehindWindow.argtypes = [wintypes.HWND, ctypes.POINTER(_DWM_BLURBEHIND)]
    dwmapi.DwmEnableBlurBehindWindow.restype = ctypes.c_long
    return gdi32, user32, dwmapi


def _is_win11() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return sys.getwindowsversion().build >= 22000
    except Exception:
        return False


def apply_window_effects(hwnd: int, dark: bool) -> bool:
    """Enable real frosted glass blur-behind on Windows 10 & Windows 11 safely."""
    if sys.platform != "win32" or not hwnd:
        return False
    ok = False
    try:
        dwmapi = ctypes.windll.dwmapi
        dark_val = ctypes.c_int(1 if dark else 0)
        dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd),
            _DWMWA_USE_IMMERSIVE_DARK_MODE,
            ctypes.byref(dark_val),
            ctypes.sizeof(dark_val),
        )
        if _is_win11():
            round_val = ctypes.c_int(_DWMWCP_ROUND)
            dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd),
                _DWMWA_WINDOW_CORNER_PREFERENCE,
                ctypes.byref(round_val),
                ctypes.sizeof(round_val),
            )
        ok = True
    except Exception:
        pass

    if _is_win11():
        try:
            user32 = ctypes.windll.user32
            accent = _ACCENT_POLICY()
            accent.AccentState = _ACCENT_ENABLE_BLURBEHIND
            accent.AccentFlags = 0
            accent.GradientColor = 0x01161B26 if dark else 0x01F4F6FA
            data = _WINDOWCOMPOSITIONATTRIBDATA()
            data.Attribute = _WCA_ACCENT_POLICY
            data.Data = ctypes.pointer(accent)
            data.SizeOfData = ctypes.sizeof(accent)
            user32.SetWindowCompositionAttribute(wintypes.HWND(hwnd), ctypes.byref(data))
            ok = True
        except Exception:
            pass
    return ok


# Window style flags to restore native taskbar click-to-minimize on frameless windows
_GWL_STYLE = -16
_WS_MINIMIZEBOX = 0x00020000
_WS_MAXIMIZEBOX = 0x00010000
_WS_SYSMENU = 0x00080000
_SWP_NOMOVE = 0x0002
_SWP_NOSIZE = 0x0001
_SWP_NOZORDER = 0x0004
_SWP_FRAMECHANGED = 0x0020


def enable_taskbar_minimize(hwnd: int) -> None:
    """Ensure a frameless window supports clicking its taskbar button to minimize/restore."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        user32 = ctypes.windll.user32
        is_64 = ctypes.sizeof(ctypes.c_void_p) == 8
        get_long = user32.GetWindowLongPtrW if is_64 else user32.GetWindowLongW
        set_long = user32.SetWindowLongPtrW if is_64 else user32.SetWindowLongW
        get_long.argtypes = [wintypes.HWND, ctypes.c_int]
        get_long.restype = ctypes.c_ssize_t if is_64 else ctypes.c_long
        set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t if is_64 else ctypes.c_long]
        set_long.restype = ctypes.c_ssize_t if is_64 else ctypes.c_long

        style = get_long(wintypes.HWND(hwnd), _GWL_STYLE)
        needed = _WS_MINIMIZEBOX | _WS_MAXIMIZEBOX | _WS_SYSMENU
        if (style & needed) != needed:
            set_long(wintypes.HWND(hwnd), _GWL_STYLE, style | needed)
            user32.SetWindowPos(
                wintypes.HWND(hwnd),
                None,
                0,
                0,
                0,
                0,
                _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOZORDER | _SWP_FRAMECHANGED,
            )
    except Exception:
        pass


def update_round_region(hwnd: int, width: int, height: int, radius: int = 22) -> None:
    """Clip Windows 10 blur region slightly inset so Qt's 8-bit anti-aliased corners stay smooth."""
    if sys.platform != "win32" or not hwnd or _is_win11():
        return
    try:
        gdi32, user32, dwmapi = _setup_win_types()
        # Never set a 1-bit SetWindowRgn: it chops Qt's smooth anti-aliased rounded edges.
        user32.SetWindowRgn(wintypes.HWND(hwnd), None, True)
        if radius <= 0:
            bb = _DWM_BLURBEHIND()
            bb.dwFlags = _DWM_BB_ENABLE
            bb.fEnable = True
            bb.hRgnBlur = None
            dwmapi.DwmEnableBlurBehindWindow(wintypes.HWND(hwnd), ctypes.byref(bb))
            return

        # Inset blur region by 1px so its edge stays hidden underneath Qt's smooth rounded rim.
        r = max(1, radius - 1)
        blur_rgn = gdi32.CreateRoundRectRgn(1, 1, max(2, width - 1), max(2, height - 1), r * 2, r * 2)
        if blur_rgn:
            bb = _DWM_BLURBEHIND()
            bb.dwFlags = _DWM_BB_ENABLE | _DWM_BB_BLURREGION
            bb.fEnable = True
            bb.hRgnBlur = blur_rgn
            dwmapi.DwmEnableBlurBehindWindow(wintypes.HWND(hwnd), ctypes.byref(bb))
            gdi32.DeleteObject(blur_rgn)
    except Exception:
        pass
