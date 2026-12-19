"""Keep optional user updates outside the signed application bundle."""

import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUNDLED = ROOT / "vendor"
SUPPORT = (
    Path.home()
    / "Library/Application Support/YouTubePremiumDownloader"
    / (f"{platform.machine()}-py{sys.version_info.major}.{sys.version_info.minor}")
)
POINTER = SUPPORT / "active"


def selected():
    if not (ROOT / "runtime-enabled").is_file():
        return BUNDLED
    try:
        name = POINTER.read_text().strip()
        if re.fullmatch(r"release-[a-z0-9_]+", name):
            path = SUPPORT / name
            if (path / "yt_dlp/__init__.py").is_file() and not path.is_symlink():
                return path
    except OSError:
        pass
    return BUNDLED


def check(path):
    code = """import sys
sys.path.insert(0, sys.argv[1])
import yt_dlp, yt_dlp_ejs
from yt_dlp.version import __version__
from yt_dlp.extractor.youtube import YoutubeIE
print(__version__)
"""
    result = subprocess.run(
        [sys.executable, "-IB", "-c", code, str(path)],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    version = result.stdout.strip()
    if not re.fullmatch(r"[0-9.]+", version):
        raise ValueError("Unexpected release version")
    return version


def update():
    SUPPORT.mkdir(mode=0o700, parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="release-", dir=SUPPORT))
    try:
        subprocess.run(
            [
                sys.executable,
                "-IB",
                "-m",
                "pip",
                "--isolated",
                "install",
                "--disable-pip-version-check",
                "--no-input",
                "--no-compile",
                "--only-binary=:all:",
                "--target",
                str(stage),
                "--index-url",
                "https://pypi.org/simple",
                "yt-dlp[default]",
            ],
            capture_output=True,
            check=True,
            timeout=180,
        )
        version = check(stage)
        if version == check(selected()):
            shutil.rmtree(stage)
            return version
        with tempfile.NamedTemporaryFile(
            mode="w", dir=SUPPORT, delete=False
        ) as pointer:
            pointer.write(stage.name)
        os.replace(pointer.name, POINTER)
        return version
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    try:
        action = sys.argv[1]
        if action == "reset":
            POINTER.unlink(missing_ok=True)
        if action == "cleanup":
            from maintenance import cleanup

            cleanup(Path(sys.argv[2]))
        else:
            print(update() if action == "update" else check(selected()))
    except Exception as exc:
        print(type(exc).__name__, file=sys.stderr)
        sys.exit(1)
