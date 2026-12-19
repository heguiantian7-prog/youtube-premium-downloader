"""Bounded, opt-in diagnostics and recovery of abandoned staging directories."""

import fcntl
import os
import re
import tempfile
import time
from contextlib import contextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path

MARKER = ".ypd-owner-v1"
LOG_DIR = Path.home() / "Library/Logs/YouTubePremiumDownloader"
enabled = False


def diagnostic(stage, detail, status=0):
    """Only callers' fixed categories and numeric codes may reach the log."""
    if not enabled or not all(
        re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", part) for part in (stage, detail)
    ):
        return
    with suppress(OSError):
        LOG_DIR.mkdir(parents=True, mode=0o700, exist_ok=True)
        path = LOG_DIR / "events.log"
        fd = os.open(
            path, os.O_APPEND | os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600
        )
        with os.fdopen(fd, "a") as log:
            if os.fstat(fd).st_size > 512 * 1024:
                log.truncate(0)
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            log.write(f"{now} {stage} {detail} {int(status)}\n")


@contextmanager
def staging(folder):
    with tempfile.TemporaryDirectory(dir=folder, prefix=".ypd-") as temp:
        directory = Path(temp)
        with (directory / MARKER).open("x") as marker:
            fcntl.flock(marker, fcntl.LOCK_EX)
            marker.write(directory.name)
            marker.flush()
            yield directory


def cleanup(folder, now=None):
    """Never remove an unmarked, active, recently used or unrecognized directory."""
    cutoff = (time.time() if now is None else now) - 86400
    for directory in folder.glob(".ypd-*"):
        try:
            if not re.fullmatch(r"\.ypd-[a-z0-9_]{8}", directory.name):
                continue
            if (
                directory.is_symlink()
                or not directory.is_dir()
                or directory.stat().st_uid != os.getuid()
            ):
                continue
            marker = directory / MARKER
            if (
                not marker.is_file()
                or marker.is_symlink()
                or marker.stat().st_mtime >= cutoff
            ):
                continue
            with marker.open("r", encoding="ascii") as handle:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if handle.read(64) != directory.name:
                    continue
                files = [p for p in directory.iterdir() if p != marker]
                if any(
                    p.is_symlink()
                    or not p.is_file()
                    or p.stat().st_mtime >= cutoff
                    or not re.fullmatch(
                        r"(?:verified\.mkv|[01]\.(?:webm|mp4|m4a)(?:\.(?:part|ytdl|tmp)|-Frag\d+)*)",
                        p.name,
                    )
                    for p in files
                ):
                    continue
                for item in files:
                    item.unlink()
                marker.unlink()
                directory.rmdir()
        except (OSError, UnicodeError):
            continue
