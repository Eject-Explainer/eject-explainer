"""Paths, settings and the GitHub repository used for updates."""
import json
import logging
import os
import re
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

try:  # written by scripts/prepare_build.py
    from ._build import REPO
except ImportError:
    REPO = ""

APP_NAME = "EjectExplainer"
SITE = "https://eject-explainer.github.io"
LOG_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME
SETTINGS = Path(os.environ.get("APPDATA", Path.home())) / APP_NAME / "settings.json"
FROZEN = getattr(sys, "frozen", False)


def resource(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "assets" / name


def license_text() -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    try:
        return (base / "LICENSE").read_text(encoding="utf-8")
    except OSError:
        return ""


def author() -> str:
    """The name on the LICENSE copyright line, or "" while it is a placeholder."""
    match = re.search(r"Copyright \(c\) \d{4} (.+)", license_text())
    name = match.group(1).strip() if match else ""
    return "" if name.startswith("<") else name


def is_installed() -> bool:
    """True when running from the installer, which leaves uninstall.exe beside us."""
    return FROZEN and (Path(sys.executable).parent / "uninstall.exe").exists()


def load_settings() -> dict:
    try:
        data = json.loads(SETTINGS.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(data: dict) -> None:
    try:
        SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS.write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        logging.exception("Could not save settings")


def setup_logging() -> None:
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(LOG_DIR / "app.log", maxBytes=500_000,
                                      backupCount=2, encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()
    logging.basicConfig(level=logging.INFO, handlers=[handler],
                        format="%(asctime)s %(levelname)s %(message)s")
