"""Windows calls made through ctypes. Import only on Windows."""
import ctypes as C
import ntpath
import os
import shutil
import string
import subprocess
import time
from ctypes import wintypes as W
from datetime import datetime, timedelta, timezone

from .core import Blocker, parse_events

k32 = C.WinDLL("kernel32", use_last_error=True)
setupapi = C.WinDLL("setupapi", use_last_error=True)
cfgmgr = C.WinDLL("cfgmgr32")

INVALID = C.c_void_p(-1).value
IOCTL_DEVICE_NUMBER = 0x2D1080
IOCTL_QUERY_PROPERTY = 0x2D1400
BUS_USB = 7


class GUID(C.Structure):
    _fields_ = [("a", W.DWORD), ("b", W.WORD), ("c", W.WORD), ("d", C.c_ubyte * 8)]


DISK_GUID = GUID(0x53F56307, 0xB6BF, 0x11D0,
                 (C.c_ubyte * 8)(0x94, 0xF2, 0, 0xA0, 0xC9, 0x1E, 0xFB, 0x8B))


class InterfaceData(C.Structure):
    _fields_ = [("size", W.DWORD), ("guid", GUID), ("flags", W.DWORD), ("reserved", C.c_void_p)]


class DevInfo(C.Structure):
    _fields_ = [("size", W.DWORD), ("guid", GUID), ("devinst", W.DWORD), ("reserved", C.c_void_p)]


class DeviceNumber(C.Structure):
    _fields_ = [("type", W.DWORD), ("number", W.DWORD), ("partition", W.DWORD)]


def _sig(func, restype, *argtypes):
    func.restype, func.argtypes = restype, argtypes


_sig(k32.CreateFileW, W.HANDLE, W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, W.HANDLE)
_sig(k32.DeviceIoControl, W.BOOL, W.HANDLE, W.DWORD, C.c_void_p, W.DWORD, C.c_void_p, W.DWORD,
     C.POINTER(W.DWORD), C.c_void_p)
_sig(k32.CloseHandle, W.BOOL, W.HANDLE)
_sig(k32.OpenProcess, W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
_sig(k32.QueryFullProcessImageNameW, W.BOOL, W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD))
_sig(setupapi.SetupDiGetClassDevsW, W.HANDLE, C.POINTER(GUID), W.LPCWSTR, W.HWND, W.DWORD)
_sig(setupapi.SetupDiEnumDeviceInterfaces, W.BOOL, W.HANDLE, C.c_void_p, C.POINTER(GUID), W.DWORD,
     C.POINTER(InterfaceData))
_sig(setupapi.SetupDiGetDeviceInterfaceDetailW, W.BOOL, W.HANDLE, C.POINTER(InterfaceData),
     C.c_void_p, W.DWORD, C.POINTER(W.DWORD), C.POINTER(DevInfo))
_sig(setupapi.SetupDiDestroyDeviceInfoList, W.BOOL, W.HANDLE)
_sig(cfgmgr.CM_Get_Parent, W.DWORD, C.POINTER(W.DWORD), W.DWORD, W.ULONG)
_sig(cfgmgr.CM_Request_Device_EjectW, W.DWORD, W.DWORD, C.POINTER(C.c_int), W.LPWSTR, W.ULONG, W.ULONG)


def _ioctl(path: str, code: int, out, in_buffer=None) -> bool:
    # Access 0 is enough for these queries, so no admin rights are needed.
    handle = k32.CreateFileW(path, 0, 3, None, 3, 0, None)
    if handle == INVALID:
        return False
    try:
        returned = W.DWORD()
        return bool(k32.DeviceIoControl(
            handle, code,
            C.byref(in_buffer) if in_buffer is not None else None,
            C.sizeof(in_buffer) if in_buffer is not None else 0,
            C.byref(out), C.sizeof(out), C.byref(returned), None))
    finally:
        k32.CloseHandle(handle)


def usb_drives() -> list[str]:
    """Drive letters on the USB bus, including external hard disks."""
    mask = k32.GetLogicalDrives()
    system = os.environ.get("SystemDrive", "C:").upper()
    drives = []
    for index, letter in enumerate(string.ascii_uppercase):
        drive = f"{letter}:"
        if not mask & (1 << index) or drive == system:
            continue
        query = (C.c_ubyte * 12)()  # all zero: device property, standard query
        result = (C.c_ubyte * 1024)()
        if _ioctl(rf"\\.\{drive}", IOCTL_QUERY_PROPERTY, result, query):
            if int.from_bytes(bytes(result[28:32]), "little") == BUS_USB:
                drives.append(drive)
    return drives


def _disk_devinst(drive: str) -> int:
    target = DeviceNumber()
    if not _ioctl(rf"\\.\{drive}", IOCTL_DEVICE_NUMBER, target):
        raise OSError(f"Could not read {drive}. Is it still plugged in?")
    devices = setupapi.SetupDiGetClassDevsW(C.byref(DISK_GUID), None, None, 0x12)
    if devices == INVALID:
        raise C.WinError(C.get_last_error())
    try:
        interface = InterfaceData(size=C.sizeof(InterfaceData))
        index = 0
        while setupapi.SetupDiEnumDeviceInterfaces(
                devices, None, C.byref(DISK_GUID), index, C.byref(interface)):
            index += 1
            buffer = C.create_string_buffer(2048)
            C.cast(buffer, C.POINTER(W.DWORD))[0] = 8 if C.sizeof(C.c_void_p) == 8 else 6
            info = DevInfo(size=C.sizeof(DevInfo))
            if not setupapi.SetupDiGetDeviceInterfaceDetailW(
                    devices, C.byref(interface), buffer, len(buffer), None, C.byref(info)):
                continue
            path = C.wstring_at(C.addressof(buffer) + 4)
            number = DeviceNumber()
            if (_ioctl(path, IOCTL_DEVICE_NUMBER, number)
                    and (number.type, number.number) == (target.type, target.number)):
                return info.devinst
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(devices)
    raise OSError(f"Could not find the device behind {drive}.")


def _read_blockers(since: datetime) -> list[Blocker]:
    query = ("*[System[Provider[@Name='Microsoft-Windows-Kernel-PnP'] and (EventID=225) "
             "and TimeCreated[timediff(@SystemTime) <= 60000]]]")
    result = subprocess.run(
        ["wevtutil", "qe", "System", f"/q:{query}", "/f:xml", "/rd:true", "/uni:true"],
        capture_output=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise OSError("Could not read the Windows System event log.")
    raw = result.stdout
    text = raw.decode("utf-16" if raw[:2] == b"\xff\xfe" else
                      "utf-16-le" if b"\0" in raw else "utf-8", errors="replace")
    return parse_events(text, since)


def eject(drive: str) -> tuple[bool, str, list[Blocker]]:
    """Try to eject. Returns (success, Windows' veto detail, blocking programs)."""
    parent = W.DWORD()
    if cfgmgr.CM_Get_Parent(C.byref(parent), _disk_devinst(drive), 0):
        raise OSError("Could not find the USB device to eject.")
    started = datetime.now(timezone.utc) - timedelta(seconds=1)
    veto_type = C.c_int()
    veto_name = C.create_unicode_buffer(260)
    code = cfgmgr.CM_Request_Device_EjectW(parent.value, C.byref(veto_type), veto_name, 260, 0)
    if code == 0 and veto_type.value == 0:
        return True, "", []
    detail = f"code {code}, veto type {veto_type.value} {veto_name.value}".strip()
    blockers: list[Blocker] = []
    for _ in range(4):  # the event can arrive slightly after the call returns
        time.sleep(0.5)
        blockers = _read_blockers(started)
        if blockers:
            break
    return False, detail, blockers


def close_program(blocker: Blocker) -> bool:
    """Ask a program to close, like clicking X. Never force-kills."""
    handle = k32.OpenProcess(0x1000, False, blocker.pid)  # query limited information
    if not handle:
        return False
    try:
        buffer = C.create_unicode_buffer(32768)
        size = W.DWORD(len(buffer))
        if not k32.QueryFullProcessImageNameW(handle, 0, buffer, C.byref(size)):
            return False
    finally:
        k32.CloseHandle(handle)
    # Process IDs get reused, so check it is still the same program.
    if ntpath.basename(buffer.value).lower() != blocker.name.lower():
        return False
    result = subprocess.run(["taskkill", "/PID", str(blocker.pid)], capture_output=True,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    return result.returncode == 0


_sig(k32.CreateMutexW, W.HANDLE, C.c_void_p, W.BOOL, W.LPCWSTR)
_instance_lock = None


def single_instance() -> bool:
    """False if the app is already open."""
    global _instance_lock
    _instance_lock = k32.CreateMutexW(None, False, "EjectExplainerMutex")
    return C.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def enable_dpi_awareness() -> None:
    try:
        C.WinDLL("shcore").SetProcessDpiAwareness(1)
    except (OSError, AttributeError):
        pass  # text is only blurrier without it


_sig(k32.GetVolumeInformationW, W.BOOL, W.LPCWSTR, W.LPWSTR, W.DWORD, C.c_void_p, C.c_void_p,
     C.c_void_p, W.LPWSTR, W.DWORD)

TOOLS = {
    "taskmgr": ("taskmgr.exe", ""),
    "resmon": ("resmon.exe", ""),
    "disks": ("diskmgmt.msc", ""),
    "indexing": ("control.exe", "/name Microsoft.IndexingOptions"),
    "safely_remove": ("rundll32.exe", "shell32.dll,Control_RunDLL hotplug.dll"),
}


def drive_info(drive: str) -> str:
    """Label and free space, for the drive list."""
    name = C.create_unicode_buffer(261)
    k32.GetVolumeInformationW(drive + "\\", name, len(name), None, None, None, None, 0)
    text = f"{drive}  {name.value or 'USB drive'}"
    try:
        usage = shutil.disk_usage(drive + "\\")
        text += f"  ({usage.free / 1e9:.1f} of {usage.total / 1e9:.1f} GB free)"
    except OSError:
        pass
    return text


def open_tool(name: str) -> None:
    program, arguments = TOOLS[name]
    os.startfile(program, arguments=arguments)


def open_drive(drive: str) -> None:
    os.startfile(drive + "\\")


def show_file(blocker: Blocker) -> bool:
    """Select the program's file in Explorer."""
    handle = k32.OpenProcess(0x1000, False, blocker.pid)
    if not handle:
        return False
    try:
        buffer = C.create_unicode_buffer(32768)
        size = W.DWORD(len(buffer))
        if not k32.QueryFullProcessImageNameW(handle, 0, buffer, C.byref(size)):
            return False
    finally:
        k32.CloseHandle(handle)
    subprocess.Popen(f'explorer.exe /select,"{buffer.value}"')
    return True


def dark_title_bar(window_id: int, dark: bool) -> None:
    try:
        dwm = C.WinDLL("dwmapi")
        user32 = C.WinDLL("user32")
        user32.GetParent.restype, user32.GetParent.argtypes = W.HWND, [W.HWND]
        dwm.DwmSetWindowAttribute.argtypes = [W.HWND, W.DWORD, C.c_void_p, W.DWORD]
        value = W.BOOL(dark)
        dwm.DwmSetWindowAttribute(user32.GetParent(window_id), 20, C.byref(value), C.sizeof(value))
    except (OSError, AttributeError):
        pass  # older Windows keeps the light title bar
