"""Generate version resources and record the GitHub repository for updates."""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from eject_explainer import __version__  # noqa: E402


def repository() -> str:
    repo = os.environ.get("GITHUB_REPOSITORY", "")  # set by GitHub Actions
    if not repo:
        try:
            url = subprocess.run(["git", "remote", "get-url", "origin"], cwd=ROOT,
                                 capture_output=True, text=True).stdout.strip()
        except OSError:
            url = ""
        match = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(\.git)?$", url)
        repo = match.group(1) if match else ""
    return repo if re.fullmatch(r"[\w.-]+/[\w.-]+", repo) else ""


repo = repository()
(ROOT / "eject_explainer" / "_build.py").write_text(f'REPO = "{repo}"\n', encoding="utf-8")
numbers = tuple(int(n) for n in __version__.split(".")) + (0,)
build = ROOT / "build"
build.mkdir(exist_ok=True)
(build / "version.txt").write_text(__version__, encoding="ascii")
strings = {"CompanyName": "Eject Explainer project", "FileDescription": "Eject Explainer",
           "FileVersion": __version__, "ProductName": "Eject Explainer",
           "ProductVersion": __version__, "OriginalFilename": "EjectExplainer.exe",
           "LegalCopyright": "MIT License"}
entries = ",".join(f"StringStruct('{k}', '{v}')" for k, v in strings.items())
(build / "version_info.txt").write_text(
    f"VSVersionInfo(ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}), "
    f"kids=[StringFileInfo([StringTable('040904B0', [{entries}])]), "
    "VarFileInfo([VarStruct('Translation', [1033, 1200])])])\n", encoding="utf-8")
print(f"Version {__version__}, update repository: {repo or '(none, updates disabled)'}")
