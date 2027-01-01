"""Native Windows splash window, shown before QApplication exists.

QSplashScreen measured ~1 s in splash.show() on the CI runner
(first top-level window: platform integration, style, font
database), which defeats the evidence clock.  A plain Win32 window
created with ctypes from a background thread paints in
milliseconds, before any heavy import, and closes when the main
window shows.

Stdlib only: importable on the thin entry path.  No-op off Windows.
"""
import ctypes
import logging
import os
import sys
import threading

from vmg import startup_profile

logger = logging.getLogger(__name__)

_thread = None
_thread_id = None
_shown = threading.Event()

if sys.platform == "win32":
    _user32 = ctypes.windll.user32
    _gdi32 = ctypes.windll.gdi32
    _kernel32 = ctypes.windll.kernel32

    _user32.DefWindowProcW.argtypes = [
        ctypes.c_void_p, ctypes.c_uint,
        ctypes.c_ulonglong, ctypes.c_longlong]
    _user32.DefWindowProcW.restype = ctypes.c_longlong
    _user32.CreateWindowExW.restype = ctypes.c_void_p
    _user32.CreateWindowExW.argtypes = [
        ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_wchar_p,
        ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p]
    _gdi32.CreateSolidBrush.restype = ctypes.c_void_p
    # Every handle-returning GDI/user32 call needs c_void_p
    # signatures, or 64-bit handles overflow ctypes' default int.
    _user32.BeginPaint.restype = ctypes.c_void_p
    _user32.BeginPaint.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    _user32.EndPaint.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    _user32.GetClientRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    _gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
    _gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
    _gdi32.SelectObject.restype = ctypes.c_void_p
    _gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    _gdi32.BitBlt.argtypes = [ctypes.c_void_p, ctypes.c_int,
                              ctypes.c_int, ctypes.c_int, ctypes.c_int,
                              ctypes.c_void_p, ctypes.c_int,
                              ctypes.c_int, ctypes.c_ulong]
    _gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
    _gdi32.SetBkMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
    _gdi32.SetTextColor.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    _user32.DrawTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p,
                                  ctypes.c_int, ctypes.c_void_p,
                                  ctypes.c_uint]
    _user32.RegisterClassW.argtypes = [ctypes.c_void_p]
    _user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    _user32.UpdateWindow.argtypes = [ctypes.c_void_p]
    _user32.DestroyWindow.argtypes = [ctypes.c_void_p]
    _user32.PostQuitMessage.argtypes = [ctypes.c_int]
    _user32.GetMessageW.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                    ctypes.c_uint, ctypes.c_uint]
    _user32.TranslateMessage.argtypes = [ctypes.c_void_p]
    _user32.DispatchMessageW.argtypes = [ctypes.c_void_p]
    _user32.PostThreadMessageW.argtypes = [
        ctypes.c_ulong, ctypes.c_uint,
        ctypes.c_ulonglong, ctypes.c_longlong]
    _kernel32.GetCurrentThreadId.restype = ctypes.c_ulong
    _kernel32.GetModuleHandleW.restype = ctypes.c_void_p

    _WNDPROC = ctypes.WINFUNCTYPE(
        ctypes.c_longlong, ctypes.c_void_p, ctypes.c_uint,
        ctypes.c_ulonglong, ctypes.c_longlong)

    class _WNDCLASS(ctypes.Structure):
        _fields_ = [
            ("style", ctypes.c_uint),
            ("lpfnWndProc", _WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", ctypes.c_void_p),
            ("hIcon", ctypes.c_void_p),
            ("hCursor", ctypes.c_void_p),
            ("hbrBackground", ctypes.c_void_p),
            ("lpszMenuName", ctypes.c_wchar_p),
            ("lpszClassName", ctypes.c_wchar_p),
        ]

    class _MSG(ctypes.Structure):
        _fields_ = [
            ("hwnd", ctypes.c_void_p),
            ("message", ctypes.c_uint),
            ("wParam", ctypes.c_ulonglong),
            ("lParam", ctypes.c_longlong),
            ("time", ctypes.c_ulong),
            ("pt_x", ctypes.c_long),
            ("pt_y", ctypes.c_long),
        ]

    class _RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    _WM_DESTROY = 0x0002
    _WM_PAINT = 0x000F
    _WM_CLOSE = 0x0010
    _WS_POPUP = 0x80000000
    _WS_VISIBLE = 0x10000000
    _SM_CXSCREEN = 0
    _SM_CYSCREEN = 1
    _DT_CENTER = 0x0001
    _DT_VCENTER = 0x0004
    _DT_SINGLELINE = 0x0020
    _TRANSPARENT = 1

    _bitmap = None

    def _load_bitmap():
        # Static splash artwork; BMP so Win32 can load it with no
        # image library on the thin path.  Missing file = text fallback.
        global _bitmap
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "images", "splash.bmp")
        _user32.LoadImageW.restype = ctypes.c_void_p
        _bitmap = _user32.LoadImageW(
            None, path, 0, 0, 0, 0x0010 | 0x2000)  # IMAGE_BITMAP,
        # LR_LOADFROMFILE | LR_CREATEDIBSECTION
        return _bitmap

    def _wnd_proc(hwnd, msg, wparam, lparam):
        if msg == _WM_PAINT:
            ps = ctypes.create_string_buffer(72)
            hdc = _user32.BeginPaint(hwnd, ps)
            rect = _RECT()
            _user32.GetClientRect(hwnd, ctypes.byref(rect))
            if _bitmap:
                mem_dc = _gdi32.CreateCompatibleDC(hdc)
                old = _gdi32.SelectObject(mem_dc, _bitmap)
                _gdi32.BitBlt(hdc, 0, 0, rect.right, rect.bottom,
                              mem_dc, 0, 0, 0x00CC0020)  # SRCCOPY
                _gdi32.SelectObject(mem_dc, old)
                _gdi32.DeleteDC(mem_dc)
            else:
                _gdi32.SetBkMode(hdc, _TRANSPARENT)
                _gdi32.SetTextColor(hdc, 0x00F5F0EB)  # near-white, BGR
                _user32.DrawTextW(
                    hdc, "PixelSpy", -1, ctypes.byref(rect),
                    _DT_CENTER | _DT_VCENTER | _DT_SINGLELINE)
            _user32.EndPaint(hwnd, ps)
            return 0
        if msg == _WM_CLOSE:
            _user32.DestroyWindow(hwnd)
            return 0
        if msg == _WM_DESTROY:
            _user32.PostQuitMessage(0)
            return 0
        return _user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    # Keep the callback alive for the process lifetime.
    _proc = _WNDPROC(_wnd_proc)

    def _run():
        global _thread_id
        _thread_id = _kernel32.GetCurrentThreadId()
        hinstance = _kernel32.GetModuleHandleW(None)
        brush = _gdi32.CreateSolidBrush(0x002A2420)  # dark slate, BGR
        wc = _WNDCLASS()
        wc.lpfnWndProc = _proc
        wc.hInstance = hinstance
        wc.hbrBackground = brush
        wc.lpszClassName = "PixelSpySplash"
        _user32.RegisterClassW(ctypes.byref(wc))
        _load_bitmap()
        width, height = (720, 450) if _bitmap else (480, 300)
        x = (_user32.GetSystemMetrics(_SM_CXSCREEN) - width) // 2
        y = (_user32.GetSystemMetrics(_SM_CYSCREEN) - height) // 2
        hwnd = _user32.CreateWindowExW(
            0, "PixelSpySplash", "PixelSpy",
            _WS_POPUP | _WS_VISIBLE,
            x, y, width, height, None, None, hinstance, None)
        if not hwnd:
            logger.warning("native splash: CreateWindowEx failed")
            _shown.set()
            return
        _user32.UpdateWindow(hwnd)
        startup_profile.mark("splash_shown")
        _shown.set()
        msg = _MSG()
        while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == _WM_CLOSE:
                _user32.DestroyWindow(hwnd)
                break
            _user32.TranslateMessage(ctypes.byref(msg))
            _user32.DispatchMessageW(ctypes.byref(msg))


def start_splash():
    """Show the splash as early as possible.  Windows only."""
    global _thread
    if sys.platform != "win32" or _thread is not None:
        return
    _thread = threading.Thread(
        target=_run, name="native-splash", daemon=True)
    _thread.start()


def close_splash():
    """Close the splash (main window is up).  Safe if never shown."""
    if sys.platform != "win32" or _thread is None:
        return
    _shown.wait(timeout=2)
    if _thread_id is not None:
        _user32.PostThreadMessageW(_thread_id, _WM_CLOSE, 0, 0)
