"""Start with Windows, using the current user's Run key. No administrator rights."""
import subprocess
import sys
from pathlib import Path

from . import config

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"


def command() -> str:
    """What Windows runs at sign-in. --tray keeps the window hidden."""
    if config.FROZEN:
        return subprocess.list2cmdline([sys.executable, "--tray"])
    python = Path(sys.executable).with_name("pythonw.exe")
    script = Path(__file__).resolve().parent.parent / "run.py"
    return subprocess.list2cmdline([str(python if python.exists() else sys.executable),
                                    str(script), "--tray"])


def _read(path: str):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            return winreg.QueryValueEx(key, config.APP_NAME)[0]
    except OSError:
        return None


def _delete(path: str) -> None:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, config.APP_NAME)
    except FileNotFoundError:
        pass


def is_enabled() -> bool:
    if not _read(RUN):
        return False
    approved = _read(APPROVED)  # Task Manager can switch a startup app off
    return not (approved and approved[0] & 1)


def enable() -> None:
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
        winreg.SetValueEx(key, config.APP_NAME, 0, winreg.REG_SZ, command())
    _delete(APPROVED)


def disable() -> None:
    _delete(RUN)


def refresh_path() -> None:
    """Fix the saved command if the app was moved or updated."""
    import winreg
    saved = _read(RUN)
    if saved and saved != command():
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            winreg.SetValueEx(key, config.APP_NAME, 0, winreg.REG_SZ, command())
