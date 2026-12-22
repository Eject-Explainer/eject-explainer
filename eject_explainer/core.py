"""Platform-independent logic: parse Windows events and explain blockers."""
import ntpath
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone

NS = "{http://schemas.microsoft.com/win/2004/08/events/event}"


@dataclass(frozen=True)
class Blocker:
    pid: int
    path: str
    device: str
    time: datetime

    @property
    def name(self) -> str:
        return ntpath.basename(self.path) or self.path or "Unknown"


@dataclass(frozen=True)
class Advice:
    title: str
    text: str
    can_close: bool


_KNOWN = {
    "system": ("Windows itself", "Windows or a driver is using the drive (indexing, virus scan, "
               "WSL or a mounted disk image). Wait a minute and try again."),
    "explorer.exe": ("File Explorer", "Close any window or preview pane showing this drive."),
    "msmpeng.exe": ("Microsoft Defender", "It is probably scanning the drive. Wait for it to finish."),
    "searchindexer.exe": ("Windows Search", "The drive is being indexed. Wait, or remove it from Indexing Options."),
    "searchprotocolhost.exe": ("Windows Search", "The drive is being indexed. Wait a minute and try again."),
    "svchost.exe": ("A Windows service", "A background service is using the drive. Wait and try again."),
    "dllhost.exe": ("Windows helper (COM Surrogate)", "Often thumbnail generation. Close folders on this drive and wait."),
}

_PROTECTED = set(_KNOWN) | {"csrss.exe", "wininit.exe", "winlogon.exe", "services.exe",
                            "lsass.exe", "smss.exe", "drvinst.exe"}


def advise(blocker: Blocker) -> Advice:
    key = blocker.name.lower()
    if blocker.pid == 4:
        key = "system"
    if key in _KNOWN:
        return Advice(*_KNOWN[key], can_close=False)
    if key in _PROTECTED:
        return Advice(blocker.name, "A core Windows process. Wait and try again.", False)
    return Advice(blocker.name, "Save your work, then close this program.", True)


def _parse_time(text: str) -> datetime:
    # Windows gives 7 to 9 fractional digits; Python accepts at most 6.
    head, _, fraction = text.rstrip("Z").partition(".")
    value = datetime.fromisoformat(head).replace(tzinfo=timezone.utc)
    return value.replace(microsecond=int(fraction[:6].ljust(6, "0") or 0))


def parse_events(xml_text: str, since: datetime) -> list[Blocker]:
    """Turn wevtutil XML output (event 225) into blockers, newest first."""
    xml_text = xml_text.lstrip("\ufeff").strip()
    if not xml_text:
        return []
    root = ET.fromstring(f"<Events>{xml_text}</Events>")
    found: dict[tuple[int, str], Blocker] = {}
    for event in root.iter(f"{NS}Event"):
        created = event.find(f"{NS}System/{NS}TimeCreated")
        if created is None:
            continue
        when = _parse_time(created.get("SystemTime", ""))
        if when < since:
            continue
        data = {d.get("Name"): (d.text or "") for d in event.iter(f"{NS}Data")}
        try:
            pid = int(data.get("ProcessId", ""), 0)
        except ValueError:
            continue
        path = data.get("ProcessName", "").rstrip("\0")
        blocker = Blocker(pid, path, data.get("DeviceInstance", ""), when)
        found.setdefault((pid, path.lower()), blocker)
    return sorted(found.values(), key=lambda b: b.time, reverse=True)
