"""Typed Win32 window-management helpers for FreeNetMeter.

Declares explicit 64-bit-safe `argtypes` and `restype` signatures on a private
`user32` WinDLL instance so handles (`HWND`) are never truncated to 32-bit `c_int`
and `HWND_TOPMOST` (-1) is marshaled reliably on 64-bit Windows.
"""

from __future__ import annotations

import ctypes
import sys
from typing import Any

# Win32 constants
_GW_HWNDPREV = 3
_GWL_EXSTYLE = -20
_WS_EX_TOPMOST = 0x00000008
_SWP_NOSIZE = 0x0001
_SWP_NOMOVE = 0x0002
_SWP_NOACTIVATE = 0x0010

_SHELL_TRAY_CLASSES = frozenset({"Shell_TrayWnd", "Shell_SecondaryTrayWnd"})
_DESKTOP_OR_SHELL_CLASSES = frozenset(
    {
        "Shell_TrayWnd",
        "Shell_SecondaryTrayWnd",
        "Progman",
        "WorkerW",
    }
)
_SHELL_POPUP_CLASSES = frozenset(
    {
        "Windows.UI.Core.CoreWindow",
        "NotifyIconOverflowWindow",
        "Shell_LightDismissPopup",
        "TaskListThumbnailWnd",
        "#32768",
    }
)

_user32_cache: Any = None


def _get_user32() -> Any:
    """Return a lazily initialized, Win64-typed user32 WinDLL instance."""
    global _user32_cache
    if _user32_cache is not None:
        return _user32_cache
    if sys.platform != "win32":
        return None

    win_dll = getattr(ctypes, "WinDLL", None)
    if win_dll is None:
        return None

    from ctypes import wintypes

    user32 = win_dll("user32", use_last_error=True)

    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowW.restype = wintypes.HWND

    user32.FindWindowExW.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
    ]
    user32.FindWindowExW.restype = wintypes.HWND

    user32.GetWindow.argtypes = [wintypes.HWND, ctypes.c_uint]
    user32.GetWindow.restype = wintypes.HWND

    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND

    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int

    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL

    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = ctypes.c_long

    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL

    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL

    _user32_cache = user32
    return _user32_cache


def _get_class_name(user32: Any, hwnd: Any) -> str:
    """Safely read Win32 window class name for an HWND."""
    if not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(64)
    length = user32.GetClassNameW(hwnd, buf, 64)
    if length <= 0:
        return ""
    return str(buf.value)


def get_tray_notify_width_px() -> int | None:
    """Return physical pixel width of Windows TrayNotifyWnd, or None if unavailable."""
    user32 = _get_user32()
    if user32 is None:
        return None
    try:
        from ctypes import wintypes

        tray_hwnd = user32.FindWindowW("Shell_TrayWnd", None)
        if not tray_hwnd:
            return None
        notify_hwnd = user32.FindWindowExW(tray_hwnd, None, "TrayNotifyWnd", None)
        if not notify_hwnd:
            return None
        rect = wintypes.RECT()
        if not user32.GetWindowRect(notify_hwnd, ctypes.byref(rect)):
            return None
        width_px = int(rect.right - rect.left)
        return width_px if width_px > 0 else None
    except Exception:
        return None


def is_fullscreen_app_active(
    widget_hwnd_int: int,
    screen_width_px: int,
    screen_height_px: int,
) -> bool:
    """Return True if a non-shell foreground window covers the entire target screen."""
    user32 = _get_user32()
    if user32 is None or screen_width_px <= 0 or screen_height_px <= 0:
        return False

    try:
        from ctypes import wintypes

        fg_hwnd = user32.GetForegroundWindow()
        if not fg_hwnd or int(fg_hwnd) == widget_hwnd_int:
            return False

        fg_cls = _get_class_name(user32, fg_hwnd)
        if fg_cls in _DESKTOP_OR_SHELL_CLASSES or fg_cls in _SHELL_POPUP_CLASSES:
            return False

        fg_rect = wintypes.RECT()
        if not user32.GetWindowRect(fg_hwnd, ctypes.byref(fg_rect)):
            return False

        fg_w = int(fg_rect.right - fg_rect.left)
        fg_h = int(fg_rect.bottom - fg_rect.top)
        return fg_w >= screen_width_px and fg_h >= screen_height_px
    except Exception:
        return False


def ensure_window_topmost(
    widget_hwnd_int: int,
    screen_width_px: int,
    screen_height_px: int,
    overlapping_taskbar: bool,
    force: bool = False,
) -> bool:
    """Keep the widget reliably topmost without stealing focus.

    Handles:
    1. Recovering `WS_EX_TOPMOST` if DirectX/fullscreen apps stripped it upon exit.
    2. Raising above `Shell_TrayWnd` / `Shell_SecondaryTrayWnd` when the user clicks
       the Windows taskbar while the widget is placed inside it.
    3. Avoiding interference with fullscreen games/videos or active Start/Tray popups.

    Returns:
        True if `SetWindowPos` was executed cleanly, False otherwise.
    """
    user32 = _get_user32()
    if user32 is None or not widget_hwnd_int:
        return False

    try:
        from ctypes import wintypes

        hwnd = wintypes.HWND(widget_hwnd_int)

        # Skip when user has a Start Menu, Search, or Tray popup open
        fg_hwnd = user32.GetForegroundWindow()
        if fg_hwnd and int(fg_hwnd) != widget_hwnd_int:
            fg_cls = _get_class_name(user32, fg_hwnd)
            if fg_cls in _SHELL_POPUP_CLASSES:
                return False

        # Respect fullscreen games/videos unless caller explicitly forces raise
        if not force and is_fullscreen_app_active(
            widget_hwnd_int, screen_width_px, screen_height_px
        ):
            return False

        ex_style = int(user32.GetWindowLongW(hwnd, _GWL_EXSTYLE))
        has_topmost = bool(ex_style & _WS_EX_TOPMOST)
        need_raise = force or (not has_topmost)

        if not need_raise and overlapping_taskbar:
            # Walk upwards in Z-order to check whether any Windows taskbar sits above us
            cur = user32.GetWindow(hwnd, _GW_HWNDPREV)
            steps = 0
            while cur and steps < 256:
                cur_cls = _get_class_name(user32, cur)
                if cur_cls in _SHELL_TRAY_CLASSES:
                    need_raise = True
                    break
                cur = user32.GetWindow(cur, _GW_HWNDPREV)
                steps += 1

        if not need_raise:
            return False

        hwnd_topmost = wintypes.HWND(-1)
        flags = _SWP_NOSIZE | _SWP_NOMOVE | _SWP_NOACTIVATE
        return bool(user32.SetWindowPos(hwnd, hwnd_topmost, 0, 0, 0, 0, flags))
    except Exception:
        return False
