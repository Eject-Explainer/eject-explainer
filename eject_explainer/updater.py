"""Update from GitHub Releases. Nothing is installed without the user's yes."""
import hashlib
import json
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Update:
    version: str
    installer_url: str
    sums_url: str
    page_url: str


def version_tuple(text: str) -> tuple[int, int, int]:
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", text.strip())
    if not match:
        raise ValueError(f"Not a version: {text!r}")
    return tuple(int(part) for part in match.groups())


def installer_name(version: str) -> str:
    return f"EjectExplainer-Setup-{version}.exe"


def parse_release(release: dict, current: str) -> Update | None:
    version = release["tag_name"].removeprefix("v")
    if version_tuple(version) <= version_tuple(current):
        return None
    assets = {a["name"]: a["browser_download_url"] for a in release.get("assets", [])}
    installer = assets.get(installer_name(version))
    sums = assets.get("SHA256SUMS.txt")
    if not installer or not sums:
        return None
    if not (installer.startswith("https://") and sums.startswith("https://")):
        raise ValueError("Release links must use HTTPS")
    return Update(version, installer, sums, release.get("html_url", ""))


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "EjectExplainer"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def check(repo: str, current: str) -> Update | None:
    try:
        raw = _get(f"https://api.github.com/repos/{repo}/releases/latest")
    except urllib.error.HTTPError as error:
        if error.code == 404:  # no releases yet
            return None
        raise
    return parse_release(json.loads(raw), current)


def verify(data: bytes, sums: str, name: str) -> None:
    for line in sums.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name:
            if hashlib.sha256(data).hexdigest() == parts[0].lower():
                return
            raise ValueError("Download is damaged or changed: checksum mismatch")
    raise ValueError(f"No checksum listed for {name}")


def download(update: Update) -> Path:
    name = installer_name(update.version)
    data = _get(update.installer_url)
    verify(data, _get(update.sums_url).decode("utf-8-sig"), name)
    path = Path(tempfile.mkdtemp(prefix="EjectExplainer-")) / name
    path.write_bytes(data)
    return path


def install(installer: Path) -> None:
    """Start the silent installer. The caller must then close the app."""
    env = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    subprocess.Popen([str(installer), "/S", "/RELAUNCH"], cwd=installer.parent, env=env)
