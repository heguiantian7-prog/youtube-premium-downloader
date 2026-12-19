import contextlib
import functools
import http.server
import io
import json
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from engine import (
    Diagnostics,
    Meter,
    Problem,
    choose,
    digest,
    merge,
    normalize,
    save,
    yt_dlp,
)


def fmt(i, name):
    return dict(
        format_id=i,
        vcodec=name,
        acodec="none",
        width=1920,
        height=1080,
        protocol="https",
        url="https://example.org",
        ext="webm",
    )


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


class Checks(unittest.TestCase):
    def test_selector(self):
        std = fmt("248", "vp09")
        v = fmt("356", "vp09")
        av = fmt("721", "av01")
        a = dict(fmt("251", "none"), acodec="opus")
        with contextlib.redirect_stdout(io.StringIO()):
            for x in [
                std,
                dict(v, width=1280, height=720),
                dict(v, has_drm=True),
                dict(v, vcodec="avc"),
                dict(v, protocol="file"),
                dict(v, format_id="356-sr", format_note="AI-upscaled"),
            ]:
                with self.assertRaises(Problem):
                    choose(dict(id="a", formats=[x, a]), "VP9")
            self.assertEqual(
                choose(dict(id="a", formats=[v, av, a, std]), "AV1"), (av, a)
            )
            self.assertEqual(
                choose(dict(id="a", formats=[v, av, a, std]), "VP9"), (v, a)
            )

    def test_url(self):
        self.assertEqual(
            normalize("https://youtu.be/aqz-KE-bpKQ?list=abc", False),
            "https://www.youtube.com/watch?v=aqz-KE-bpKQ",
        )
        self.assertEqual(
            normalize("https://youtube.com/watch?v=aqz-KE-bpKQ&list=abc", True),
            "https://www.youtube.com/playlist?list=abc",
        )
        with self.assertRaises(Problem):
            normalize("https://youtube.com.example.org/watch?v=aqz-KE-bpKQ", False)

    def pipeline(self, video_enc, audio_enc, vid, codec, ext):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            vpath = p / ("v." + ext)
            apath = p / ("a.webm" if audio_enc == "libopus" else "a.m4a")
            subprocess.run(
                [
                    "ffmpeg",
                    "-loglevel",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=blue:s=1920x1080:r=10:d=1",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=duration=1",
                    "-map",
                    "0:v",
                    "-c:v",
                    video_enc,
                    *(
                        ["-preset", "12", "-svtav1-params", "log-level=0"]
                        if codec == "av01"
                        else ["-speed", "8", "-deadline", "realtime"]
                    ),
                    str(vpath),
                    "-map",
                    "1:a",
                    "-c:a",
                    audio_enc,
                    str(apath),
                ],
                check=True,
            )
            with http.server.ThreadingHTTPServer(
                ("127.0.0.1", 0), functools.partial(Handler, directory=d)
            ) as server:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                url = "http://127.0.0.1:%d/" % server.server_port
                v = dict(
                    fmt(vid, codec),
                    url=url + vpath.name,
                    ext=ext,
                    filesize=vpath.stat().st_size,
                )
                a = dict(
                    fmt("251", "none"),
                    url=url + apath.name,
                    acodec=audio_enc,
                    ext=apath.suffix[1:],
                )
                info = {
                    "id": "ABCDEFGHIJK",
                    "title": "test/a",
                    "duration": 1,
                    "formats": [v, a],
                }
                out = io.StringIO()
                with (
                    yt_dlp.YoutubeDL(
                        dict(
                            quiet=True, noprogress=True, logger=Diagnostics(), proxy=""
                        )
                    ) as y,
                    contextlib.redirect_stdout(out),
                ):
                    for _ in range(2):
                        save(y, Meter(), info, *choose(info, "VP9"), p)
                    with self.assertRaises(Problem):
                        merge(vpath, apath, p / "bad.test.mkv", "wrong", 1)
                server.shutdown()
                items = [
                    json.loads(line)
                    for line in out.getvalue().splitlines()
                    if '"path"' in line
                ]
                self.assertEqual(len(items), 2)
                self.assertNotEqual(items[0]["path"], items[1]["path"])
                self.assertEqual(items[0]["vhash"], digest(vpath, "v:0"))
                self.assertEqual(items[0]["ahash"], digest(apath, "a:0"))
                self.assertFalse(list(p.glob(".ypd-*")))

    def test_vp9_opus(self):
        self.pipeline("libvpx-vp9", "libopus", "356", "vp09", "webm")

    def test_av1_aac(self):
        self.pipeline("libsvtav1", "aac", "721", "av01", "mp4")


if __name__ == "__main__":
    unittest.main(verbosity=2)
