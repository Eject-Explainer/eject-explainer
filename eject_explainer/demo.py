"""Fake Windows layer, to try every screen and failure without touching a drive."""
import time
from datetime import datetime, timezone

from .core import Blocker

SCENARIOS = ("success", "busy", "unknown", "error", "nodrive", "update")


class DemoApi:
    def __init__(self, scenario: str):
        self.scenario = scenario
        self.closed = False

    def drive_info(self, drive):
        return f"{drive}  HOLIDAY PHOTOS  (9.4 of 32.0 GB free)"

    def open_tool(self, name):
        raise OSError("Windows tools do not open in demo mode")

    def open_drive(self, drive):
        raise OSError("Drives do not open in demo mode")

    def show_file(self, blocker):
        return False

    def usb_drives(self):
        return [] if self.scenario == "nodrive" else ["E:"]

    def eject(self, drive):
        time.sleep(0.5)
        if self.scenario == "error":
            raise OSError("Simulated failure")
        if self.scenario == "unknown":
            return False, "simulated veto", []
        if self.scenario == "busy" and not self.closed:
            now = datetime.now(timezone.utc)
            return False, "simulated veto", [
                Blocker(1234, r"C:\Demo\vlc.exe", "", now),
                Blocker(4, "System", "", now),
            ]
        return True, "", []

    def close_program(self, blocker):
        self.closed = True  # the next eject succeeds
        return True
