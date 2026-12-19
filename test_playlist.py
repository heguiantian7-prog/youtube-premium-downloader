import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch

from engine import Reader
from engine import main as run
from test_engine import fmt


class Playlist(TestCase):
    def test_mix(self):
        with TemporaryDirectory() as tmp:
            req = dict(
                url="https://www.youtube.com/playlist?list=PLtest",
                playlist=True,
                folder=tmp,
                preference="Auto",
                download=True,
            )
            one = "aaaaaaaaaaa"
            two = "bbbbbbbbbbb"
            three = "ccccccccccc"
            items = [
                {"entries": [{"id": one}, {"id": two}, {"id": two}, {"id": three}]},
                dict(id=one, formats=[fmt("248", "vp09")]),
                dict(
                    id=two,
                    formats=[
                        fmt("356", "vp09"),
                        dict(fmt("251", "none"), acodec="opus"),
                    ],
                ),
                dict(id=three, formats=[dict(fmt("721", "av01"), has_drm=True)]),
            ]
            events = io.StringIO()
            with (
                contextlib.redirect_stdout(events),
                patch.object(Reader, "extract_info", side_effect=items),
                patch("engine.save") as save,
            ):
                run(req)
                save.assert_called_once()
                self.assertEqual(save.call_args.args[2]["id"], two)
            self.assertEqual(
                json.loads(events.getvalue().splitlines()[-1]),
                dict(done=True, count=1, total=3),
            )

    def test_no_auth(self):
        with TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty.txt"
            empty.write_text("# Netscape HTTP Cookie File\n")
            setting = Path(tmp) / "yt-dlp.conf"
            setting.write_text('--cookies "' + str(empty) + '"\n')
            req = dict(
                url="https://youtu.be/aaaaaaaaaaa",
                playlist=False,
                folder=tmp,
                preference="Auto",
                download=False,
                settings=str(setting),
            )
            with (
                contextlib.redirect_stdout(io.StringIO()),
                patch.object(
                    Reader,
                    "extract_info",
                    return_value=dict(id="aaaaaaaaaaa", formats=[]),
                ),
            ):
                run(req)
            self.assertEqual(empty.read_text(), "# Netscape HTTP Cookie File\n")


if __name__ == "__main__":
    main()
