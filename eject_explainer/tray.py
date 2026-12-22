"""Notification area (system tray) icon, made with ctypes. Import only on Windows.

The icon has its own thread and hidden window. It never touches Tk: it only
calls emit(event), and the app reads those events on the UI thread.
"""
import ctypes as C
import logging
import threading
from ctypes import wintypes as W

CLASS_NAME = "EjectExplainerTray"  # the installer looks for this name
WM_DESTROY, WM_CLOSE, WM_TIMER, WM_APP = 0x0002, 0x0010, 0x0113, 0x8000
WM_ICON, WM_SHOW, WM_EXIT_APP = WM_APP + 1, WM_APP + 2, WM_APP + 3
CLICKS = {0x0202, 0x0203, 0x0405}  # left click, double click, notification click
RIGHT_CLICK = 0x0205
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 1, 2, 4, 0x10

LRESULT = C.c_ssize_t
WNDPROC = C.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)


class WNDCLASS(C.Structure):
    _fields_ = [("style", W.UINT), ("proc", WNDPROC), ("cls_extra", C.c_int), ("wnd_extra", C.c_int),
                ("instance", W.HINSTANCE), ("icon", W.HICON), ("cursor", W.HANDLE),
                ("background", W.HBRUSH), ("menu", W.LPCWSTR), ("name", W.LPCWSTR)]


class NOTIFYICONDATA(C.Structure):
    _fields_ = [("size", W.DWORD), ("hwnd", W.HWND), ("id", W.UINT), ("flags", W.UINT),
                ("message", W.UINT), ("icon", W.HICON), ("tip", W.WCHAR * 128),
                ("state", W.DWORD), ("state_mask", W.DWORD), ("info", W.WCHAR * 256),
                ("version", W.UINT), ("info_title", W.WCHAR * 64), ("info_flags", W.DWORD),
                ("guid", C.c_ubyte * 16), ("balloon_icon", W.HICON)]


user32 = C.WinDLL("user32", use_last_error=True)
shell32 = C.WinDLL("shell32", use_last_error=True)
k32 = C.WinDLL("kernel32", use_last_error=True)


def _sig(func, restype, *argtypes):
    func.restype, func.argtypes = restype, argtypes


_sig(k32.GetModuleHandleW, W.HMODULE, W.LPCWSTR)
_sig(user32.RegisterClassW, W.ATOM, C.POINTER(WNDCLASS))
_sig(user32.CreateWindowExW, W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, C.c_int, C.c_int,
     C.c_int, C.c_int, W.HWND, W.HMENU, W.HINSTANCE, C.c_void_p)
_sig(user32.DefWindowProcW, LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
_sig(user32.DestroyWindow, W.BOOL, W.HWND)
_sig(user32.GetMessageW, W.BOOL, C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT)
_sig(user32.TranslateMessage, W.BOOL, C.POINTER(W.MSG))
_sig(user32.DispatchMessageW, LRESULT, C.POINTER(W.MSG))
_sig(user32.PostMessageW, W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
_sig(user32.PostQuitMessage, None, C.c_int)
_sig(user32.FindWindowW, W.HWND, W.LPCWSTR, W.LPCWSTR)
_sig(user32.AllowSetForegroundWindow, W.BOOL, W.DWORD)
_sig(user32.RegisterWindowMessageW, W.UINT, W.LPCWSTR)
_sig(user32.SetTimer, C.c_size_t, W.HWND, C.c_size_t, W.UINT, C.c_void_p)
_sig(user32.KillTimer, W.BOOL, W.HWND, C.c_size_t)
_sig(user32.LoadImageW, W.HANDLE, W.HINSTANCE, W.LPCWSTR, W.UINT, C.c_int, C.c_int, W.UINT)
_sig(user32.LoadIconW, W.HICON, W.HINSTANCE, C.c_void_p)
_sig(user32.GetSystemMetrics, C.c_int, C.c_int)
_sig(user32.CreatePopupMenu, W.HMENU)
_sig(user32.AppendMenuW, W.BOOL, W.HMENU, W.UINT, C.c_size_t, W.LPCWSTR)
_sig(user32.SetMenuDefaultItem, W.BOOL, W.HMENU, W.UINT, W.UINT)
_sig(user32.TrackPopupMenu, C.c_int, W.HMENU, W.UINT, C.c_int, C.c_int, C.c_int, W.HWND, C.c_void_p)
_sig(user32.DestroyMenu, W.BOOL, W.HMENU)
_sig(user32.GetCursorPos, W.BOOL, C.POINTER(W.POINT))
_sig(user32.SetForegroundWindow, W.BOOL, W.HWND)
_sig(shell32.Shell_NotifyIconW, W.BOOL, W.DWORD, C.POINTER(NOTIFYICONDATA))


def signal_running(message: int) -> bool:
    """Send WM_SHOW or WM_EXIT_APP to a copy of the app that is already running."""
    window = user32.FindWindowW(CLASS_NAME, None)
    if not window:
        return False
    user32.AllowSetForegroundWindow(0xFFFFFFFF)
    return bool(user32.PostMessageW(window, message, 0, 0))


class Tray:
    def __init__(self, icon_path: str, menu_items, emit):
        """menu_items() returns (label, event, checked) tuples, or None for a separator."""
        self.icon_path, self.menu_items, self.emit = icon_path, menu_items, emit
        self.hwnd = None
        self._data = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> bool:
        self._thread.start()
        self._ready.wait(5)
        return bool(self.hwnd)

    def stop(self) -> None:
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
            self._thread.join(2)

    def notify(self, title: str, text: str) -> None:
        if not self._data:
            return
        data = NOTIFYICONDATA.from_buffer_copy(self._data)
        data.flags |= NIF_INFO
        data.info_title, data.info = title[:63], text[:255]
        data.info_flags = 1  # information icon
        shell32.Shell_NotifyIconW(NIM_MODIFY, C.byref(data))

    # ---- tray thread ------------------------------------------------------
    def _run(self):
        try:
            self._create()
        except OSError:
            logging.exception("Could not create the tray icon")
            return
        finally:
            self._ready.set()
        message = W.MSG()
        while user32.GetMessageW(C.byref(message), None, 0, 0) > 0:
            user32.TranslateMessage(C.byref(message))
            user32.DispatchMessageW(C.byref(message))

    def _create(self):
        instance = k32.GetModuleHandleW(None)
        self._proc = WNDPROC(self._window_proc)  # keep a reference
        self._restarted = user32.RegisterWindowMessageW("TaskbarCreated")
        window_class = WNDCLASS(proc=self._proc, instance=instance, name=CLASS_NAME)
        if not user32.RegisterClassW(C.byref(window_class)):
            raise C.WinError(C.get_last_error())
        hwnd = user32.CreateWindowExW(0, CLASS_NAME, "Eject Explainer", 0, 0, 0, 0, 0,
                                      None, None, instance, None)
        if not hwnd:
            raise C.WinError(C.get_last_error())
        size = user32.GetSystemMetrics(49)  # small icon width
        icon = user32.LoadImageW(None, self.icon_path, 1, size, size, 0x10)
        self._data = NOTIFYICONDATA(
            size=C.sizeof(NOTIFYICONDATA), hwnd=hwnd, id=1,
            flags=NIF_MESSAGE | NIF_ICON | NIF_TIP, message=WM_ICON,
            icon=icon or user32.LoadIconW(None, C.c_void_p(32512)), tip="Eject Explainer")
        self.hwnd = hwnd
        self._add()

    def _add(self):
        # At sign-in the taskbar may not exist yet, so keep trying.
        if not shell32.Shell_NotifyIconW(NIM_ADD, C.byref(self._data)):
            user32.SetTimer(self.hwnd, 1, 2000, None)
        else:
            user32.KillTimer(self.hwnd, 1)

    def _window_proc(self, hwnd, message, wparam, lparam):
        try:
            if message == WM_ICON:
                if lparam & 0xFFFF in CLICKS:
                    self.emit("show")
                elif lparam & 0xFFFF == RIGHT_CLICK:
                    self._menu()
                return 0
            if message == WM_SHOW:
                self.emit("show")
                return 0
            if message == WM_EXIT_APP:
                self.emit("exit")
                return 0
            if message == WM_TIMER or message == getattr(self, "_restarted", None):
                if self._data:
                    self._add()
                return 0
            if message == WM_CLOSE:
                user32.DestroyWindow(hwnd)
                return 0
            if message == WM_DESTROY:
                shell32.Shell_NotifyIconW(NIM_DELETE, C.byref(self._data))
                user32.PostQuitMessage(0)
                return 0
        except Exception:
            logging.exception("Tray icon error")
        return user32.DefWindowProcW(hwnd, message, wparam, lparam)

    def _menu(self):
        items = self.menu_items()
        menu = user32.CreatePopupMenu()
        for number, item in enumerate(items, 1):
            if item is None:
                user32.AppendMenuW(menu, 0x800, 0, None)
            else:
                label, _event, checked = item
                user32.AppendMenuW(menu, 0x8 if checked else 0, number, label)
        user32.SetMenuDefaultItem(menu, 1, 1)
        point = W.POINT()
        user32.GetCursorPos(C.byref(point))
        user32.SetForegroundWindow(self.hwnd)  # so the menu closes when you click away
        choice = user32.TrackPopupMenu(menu, 0x100 | 0x2, point.x, point.y, 0, self.hwnd, None)
        user32.PostMessageW(self.hwnd, 0, 0, 0)
        user32.DestroyMenu(menu)
        if choice:
            self.emit(items[choice - 1][1])
