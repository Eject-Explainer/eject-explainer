"""Create the portable zip and SHA256SUMS.txt."""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from eject_explainer import __version__  # noqa: E402

release = ROOT / "dist" / "release"
shutil.make_archive(str(release / f"EjectExplainer-Portable-{__version__}"), "zip",
                    ROOT / "dist", "EjectExplainer")
lines = [f"{hashlib.sha256(f.read_bytes()).hexdigest()} *{f.name}"
         for f in sorted(release.iterdir()) if f.name != "SHA256SUMS.txt"]
(release / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="ascii")
