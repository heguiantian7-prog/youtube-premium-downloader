import contextlib
import functools
import http.server
import io
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import engine
import maintenance
import runtime
from test_engine import Handler, fmt


class SafetyTests(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def test_rendition_boundaries(self):
        video = fmt("616", "vp09")
        for w, h in [
            (1920, 804),
            (1920, 1080),
            (1440, 1080),
            (1080, 1920),
            (804, 1920),
        ]:
            self.assertTrue(engine.premium(dict(video, width=w, height=h)))
        for w, h in [
            (1280, 720),
            (3840, 2160),
            (7680, 4320),
            (1920, 1440),
            (2560, 1080),
            (None, 1080),
        ]:
            self.assertFalse(engine.premium(dict(video, width=w, height=h)))
        new = dict(video, format_id="999")
        self.assertTrue(engine.premium(dict(new, format_note="1080p Premium")))
        for candidate in [
            new,
            dict(video, format_note="1080p standard"),
            dict(new, format_note="2160p Premium"),
            dict(video, format_id="614", format_note="Premium"),
            dict(video, format_note="non-premium"),
            dict(new, format_note="Premium", has_drm=True),
        ]:
            self.assertFalse(engine.premium(candidate))

    def test_fragment_count_and_size(self):
        part = self.folder / "test"
        part.write_bytes(b"abc")
        for protocol in ("m3u8_native", "http_dash_segments"):
            meter = engine.Meter()
            stream = dict(protocol=protocol, filesize_approx=500)
            meter.start_track(stream, "test", 0, 1)
            meter(dict(status="finished", fragment_count=5, fragment_index=4))
            with self.assertRaisesRegex(engine.Problem, "fragments"):
                meter.check(stream, part)
            meter(dict(status="finished", fragment_index=5))
            meter.check(stream, part)
            with self.assertRaisesRegex(engine.Problem, "size"):
                meter.check(dict(stream, filesize=4), part)

    def test_reject_invalid_and_short_tracks(self):
        bad = self.folder / "bad.m4a"
        bad.write_bytes(b"broken")
        with self.assertRaises(engine.Problem):
            engine.check_track(bad, "a:0", 10)
        sound = self.folder / "short.m4a"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=duration=1",
                str(sound),
            ],
            check=True,
        )
        with self.assertRaisesRegex(engine.Problem, "duration"):
            engine.check_track(sound, "a:0", 10)

    def test_cleanup_only_owned_inactive_old_files(self):
        old = self.folder / ".ypd-12345678"
        old.mkdir()
        (old / "0.webm.part-Frag7").touch()
        future = time.time() + 90000
        maintenance.cleanup(self.folder, now=future)
        self.assertTrue(old.exists())
        (old / maintenance.MARKER).write_text(old.name)
        maintenance.cleanup(self.folder)
        self.assertTrue(old.exists())
        extra = old / "keep.txt"
        extra.touch()
        maintenance.cleanup(self.folder, now=future)
        self.assertTrue(extra.exists())
        extra.unlink()
        with maintenance.staging(self.folder) as active:
            maintenance.cleanup(self.folder, now=future)
            self.assertTrue(active.exists())
            self.assertFalse(old.exists())

    def test_logs_exclude_content(self):
        with (
            patch.object(maintenance, "LOG_DIR", self.folder),
            patch.object(maintenance, "enabled", True),
        ):
            engine.explain(ValueError("private URL and file contents"))
            engine.Diagnostics().error("private URL and file contents")
            log = (self.folder / "events.log").read_text()
            self.assertIn("ValueError", log)
            self.assertNotIn("private", log)

    def test_account_file_passed_only_on_request(self):
        empty = self.folder / "empty.txt"
        empty.write_text("# Netscape HTTP Cookie File\\n")
        with (
            patch("engine.Reader") as reader,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            reader.return_value.__enter__.return_value.extract_info.return_value = {
                "id": "aaaaaaaaaaa",
                "formats": [],
            }
            args = dict(
                url="https://youtu.be/aaaaaaaaaaa",
                folder=str(self.folder),
                playlist=False,
                download=False,
                preference="Auto",
            )
            engine.main(args)
            self.assertNotIn("cookiefile", reader.call_args.args[0])
            engine.main(dict(args, accountFile=str(empty)))
            self.assertEqual(reader.call_args.args[0]["cookiefile"], str(empty))

    def test_broken_update_preserves_active_version(self):
        pointer = self.folder / "active"
        pointer.write_text("release-old")
        with (
            patch.object(runtime, "SUPPORT", self.folder),
            patch.object(runtime, "POINTER", pointer),
            patch.object(runtime.subprocess, "run"),
            patch.object(runtime, "check", side_effect=ValueError),
        ):
            with self.assertRaises(ValueError):
                runtime.update()
        self.assertEqual(pointer.read_text(), "release-old")
        self.assertEqual(list(self.folder.iterdir()), [pointer])

    def test_cropped_hls_and_missing_segment(self):
        # Real local fragmented MP4 input, no account or external traffic.
        playlist = self.folder / "test.m3u8"
        audio = self.folder / "a.m4a"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=blue:s=1920x804:r=4:d=3",
                "-c:v",
                "libvpx-vp9",
                "-speed",
                "8",
                "-deadline",
                "realtime",
                "-g",
                "4",
                "-f",
                "hls",
                "-hls_time",
                "1",
                "-hls_segment_type",
                "fmp4",
                "-hls_list_size",
                "0",
                str(playlist),
            ],
            check=True,
        )
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=duration=3",
                str(audio),
            ],
            check=True,
        )
        handler = functools.partial(Handler, directory=str(self.folder))
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            host = f"http://127.0.0.1:{server.server_port}/"
            video = dict(
                fmt("616", "vp09"),
                height=804,
                ext="mp4",
                url=host + playlist.name,
                protocol="m3u8_native",
            )
            sound = dict(
                fmt("140", "none"), acodec="aac", url=host + audio.name, ext="m4a"
            )
            info = dict(
                id="aaaaaaaaaaa", formats=[video, sound], title="Fixture", duration=3
            )
            meter = engine.Meter()
            options = dict(
                quiet=True,
                noprogress=True,
                logger=engine.Diagnostics(),
                proxy="",
                fragment_retries=0,
                skip_unavailable_fragments=False,
                progress_hooks=[meter],
            )
            try:
                with (
                    engine.Reader(options) as reader,
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    engine.save(
                        reader, meter, info, *engine.choose(info, "Auto"), self.folder
                    )
                    self.assertEqual(len(list(self.folder.glob("*.mkv"))), 1)
                    (self.folder / "test1.m4s").unlink()
                    with self.assertRaises(
                        (engine.Problem, engine.yt_dlp.utils.DownloadError)
                    ):
                        engine.save(reader, meter, info, video, sound, self.folder)
                    self.assertEqual(len(list(self.folder.glob("*.mkv"))), 1)
            finally:
                server.shutdown()
