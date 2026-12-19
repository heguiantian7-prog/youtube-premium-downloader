"""YouTube Premium only. Compare compressed track payloads before and after MKV muxing."""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import maintenance
import runtime

sys.path.insert(0, str(runtime.selected()))
import yt_dlp

# The app launches a separate worker for each request.
_translations = {}


def set_language(language):
    global _translations
    _translations = {}
    if language == "ja":
        path = Path(__file__).resolve().parent / "ja.lproj" / "engine.json"
        _translations = json.loads(path.read_text(encoding="utf-8"))


def tr(message):
    return _translations.get(message, message)


class Problem(Exception):
    pass


class Reader(yt_dlp.YoutubeDL):
    def save_cookies(self):
        # Leave the user's input unchanged on exit.
        pass


class Diagnostics:
    def debug(self, *args):
        pass

    def warning(self, message):
        maintenance.diagnostic("yt-dlp.warning", failure_category(message))

    def error(self, message):
        maintenance.diagnostic("yt-dlp.error", failure_category(message))


def emit(**data):
    print(json.dumps(data, ensure_ascii=False), flush=True)


def normalize(raw, playlist):
    parsed = urlsplit(raw.strip())
    if parsed.scheme != "https" or parsed.hostname not in (
        "youtube.com",
        "www.youtube.com",
        "music.youtube.com",
        "m.youtube.com",
        "youtu.be",
    ):
        raise Problem(tr("Enter a YouTube URL starting with https://."))
    query = parse_qs(parsed.query)
    if playlist:
        key = query.get("list", [""])[0]
        if not re.fullmatch("[A-Za-z0-9_-]{2,150}", key):
            raise Problem(tr("Enter a playlist URL that contains list=."))
        return "https://www.youtube.com/playlist?list=" + key
    key = query.get("v", [""])[0]
    if parsed.hostname == "youtu.be" or parsed.path.startswith(
        ("/shorts/", "/embed/", "/live/")
    ):
        key = parsed.path.strip("/").split("/")[-1]
    if not re.fullmatch("[A-Za-z0-9_-]{11}", key):
        raise Problem(tr("Enter a video URL or switch to Playlist."))
    return watch(key)


def watch(key):
    return "https://www.youtube.com/watch?v=" + key


PREMIUM_IDS = {"356": "VP9", "616": "VP9", "721": "AV1"}
STANDARD_IDS = {"137", "248", "270", "299", "303", "399", "614", "617", "699"}


def codec(stream):
    name = stream.get("vcodec") or ""
    if name.startswith(("vp09", "vp9")):
        return "VP9"
    if name.startswith(("av01", "av1")):
        return "AV1"
    if name.startswith("avc"):
        return "H.264"
    return name


def good(stream):
    note = (stream.get("format_note") or "").lower()
    return (
        not stream.get("has_drm")
        and not any(flag in note for flag in ("damaged", "missing pot", "ai-upscaled"))
        and bool(stream.get("url"))
        and stream.get("protocol") in ("https", "m3u8_native", "http_dash_segments")
    )


def full_hd(stream):
    # Cropped and portrait renditions can touch either edge of the 1080p box.
    width, height = stream.get("width"), stream.get("height")
    if not width or not height or min(width, height) <= 0:
        return False
    short, long = sorted((width, height))
    return short <= 1080 and long <= 1920 and (short == 1080 or long == 1920)


def premium(stream):
    if not (good(stream) and full_hd(stream) and stream.get("acodec") == "none"):
        return False
    family = codec(stream)
    ident = str(stream.get("format_id", "")).split("-")[0]
    if family not in ("VP9", "AV1") or ident in STANDARD_IDS:
        return False
    note = (stream.get("format_note") or "").lower()
    if re.search(r"\b(?:standard|non[- ]?premium|not premium)\b", note):
        return False
    labels = re.findall(r"\b(\d{3,4})p", note)
    if any(label != "1080" for label in labels):
        return False
    if ident in PREMIUM_IDS:
        return PREMIUM_IDS[ident] == family
    # New IDs need explicit positive evidence, never just a high bitrate.
    return bool(
        ident.isdigit()
        and re.search(r"\bpremium\b", note)
        and ("1080" in labels or re.fullmatch(r"premium", note.strip()))
    )


def rate(stream):
    return stream.get("vbr") or stream.get("tbr") or 0


def describe(stream):
    bitrate = rate(stream)
    return (
        codec(stream)
        + "  ·  "
        + (f"{bitrate / 1000:.2f} Mbps" if bitrate else tr("Unknown bitrate"))
        + "  ·  "
        + stream["format_id"]
    )


def choose(info, preference):
    if info.get("live_status") in ("is_live", "is_upcoming", "post_live"):
        raise Problem(tr("Live streams are not supported."))
    formats = info.get("formats", [])
    candidates = [stream for stream in formats if premium(stream)]
    standard = [
        stream
        for stream in formats
        if good(stream)
        and full_hd(stream)
        and stream.get("vcodec") != "none"
        and not premium(stream)
        and "premium" not in (stream.get("format_note") or "").lower()
    ]
    audio = [
        stream
        for stream in formats
        if good(stream)
        and stream.get("vcodec") == "none"
        and stream.get("acodec") not in (None, "none")
        and stream.get("ext") in ("m4a", "webm", "mp4")
    ]
    best = max(
        candidates,
        key=lambda stream: (
            codec(stream) == preference,
            rate(stream),
            stream["format_id"].startswith("356"),
        ),
        default=None,
    )
    base = max(
        standard,
        key=lambda stream: (
            best is not None and codec(stream) == codec(best),
            rate(stream),
        ),
        default=None,
    )
    sound = max(
        audio,
        key=lambda stream: (
            stream.get("language_preference") or 0,
            "drc" not in stream["format_id"],
            stream.get("abr") or rate(stream),
        ),
        default=None,
    )
    emit(
        title=info.get("title") or info["id"],
        premium=describe(best) if best else tr("Unavailable"),
        normal=describe(base) if base else tr("Unavailable"),
        audio=(
            sound["acodec"]
            + "  ·  "
            + str(round(sound.get("abr") or rate(sound)))
            + " kbps"
        )
        if sound
        else tr("Unavailable"),
        variants="  /  ".join(
            dict.fromkeys(describe(stream) for stream in candidates if stream != best)
        ),
    )
    if not best:
        raise Problem(
            tr("No 1080p Premium stream found. Standard formats were skipped.")
        )
    if not sound:
        raise Problem(tr("No compatible audio stream found."))
    return best, sound


def command(args):
    process = subprocess.Popen(
        args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    try:
        output, errors = process.communicate()
        if process.returncode or errors:
            category = "invalid-data" if b"Invalid data" in errors else "media-error"
            maintenance.diagnostic(args[0], category, process.returncode)
            raise Problem(
                tr(
                    "Media processing failed. Check the input files and available disk space."
                )
            )
        return output.decode().strip()
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def inspect(path, spec):
    metadata = json.loads(
        command(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                spec,
                "-show_entries",
                "stream=codec_name,height,width,duration:format=duration",
                "-of",
                "json",
                str(path),
            ]
        )
    )
    if not metadata.get("streams"):
        raise Problem(tr("Download incomplete."))
    return metadata


def check_track(path, spec, expected_duration):
    metadata = inspect(path, spec)
    track = metadata["streams"][0]
    duration = track.get("duration") or metadata.get("format", {}).get("duration")
    if expected_duration and duration:
        if abs(float(duration) - expected_duration) > max(
            1.5, expected_duration * 0.001
        ):
            raise Problem(tr("The duration does not match the source."))
    # Decode to a null sink. No decoded samples are used for the saved MKV.
    args = [
        "ffmpeg",
        "-v",
        "error",
        "-xerror",
        "-err_detect",
        "explode",
        "-i",
        str(path),
        "-map",
        "0:" + spec,
    ]
    if spec == "v:0":
        args += ["-fps_mode", "passthrough", "-enc_time_base:v", "1:1000000"]
    command([*args, "-f", "null", "-"])
    return track


def digest(path, spec):
    val = command(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-i",
            str(path),
            "-map",
            "0:" + spec,
            "-c",
            "copy",
            "-f",
            "hash",
            "-hash",
            "sha256",
            "-",
        ]
    )
    if not re.fullmatch("SHA256=[0-9A-Fa-f]{64}", val):
        raise Problem(tr("Could not verify the track hash."))
    return val[7:]


def merge(video_path, audio_path, target, expected, duration, selected_video=None):
    emit(message=tr("Checking downloaded tracks…"), progress=0.77)
    original = check_track(video_path, "v:0", duration)
    check_track(audio_path, "a:0", duration)
    if selected_video is not None and any(
        original.get(key) != selected_video.get(key) for key in ("width", "height")
    ):
        raise Problem(tr("The video resolution or codec changed."))
    emit(message=tr("Merging tracks without re-encoding…"), progress=0.82)
    command(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-n",
            "-i",
            str(video_path),
            "-i",
            str(audio_path),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c",
            "copy",
            str(target),
        ]
    )
    meta = inspect(target, "v:0")
    video = meta["streams"][0]
    if (
        not full_hd(video)
        or video.get("codec_name") != expected.lower()
        or any(
            original.get(key) != video.get(key)
            for key in ("width", "height", "codec_name")
        )
    ):
        raise Problem(tr("The video resolution or codec changed."))
    if duration and abs(float(meta["format"]["duration"]) - duration) > max(
        3, duration * 0.005
    ):
        raise Problem(tr("The duration does not match the source."))
    result = {}
    for src, spec, label, key, step in (
        (video_path, "v:0", tr("video"), "vhash", 0.84),
        (audio_path, "a:0", tr("audio"), "ahash", 0.94),
    ):
        emit(
            message=tr("Comparing {track} before and after MKV muxing…").format(
                track=label
            ),
            progress=step,
        )
        before = digest(src, spec)
        if digest(target, spec) != before:
            raise Problem(
                tr(
                    "Verification failed for the {track} track. No file was saved."
                ).format(track=label)
            )
        result[key] = before
    return result


def publish(src, folder, title, key):
    safe = re.sub(r"[/\\:\x00-\x1f\x7f]", "_", title).strip(" .") or "Video"
    safe = safe.encode()[:165].decode(errors="ignore")
    for number in range(1, 10001):
        suffix = "" if number == 1 else f" ({number})"
        dst = folder / f"{safe} [{key}] Premium{suffix}.mkv"
        try:
            os.link(src, dst)
        except FileExistsError:
            continue
        except OSError:
            try:
                destination = dst.open("xb")
            except FileExistsError:
                continue
            try:
                with destination, src.open("rb") as original:
                    shutil.copyfileobj(original, destination)
            except BaseException:
                dst.unlink(missing_ok=True)
                raise
        return dst
    raise Problem(tr("Too many files share this name."))


class Meter:
    start = span = last = 0
    label = ""

    def start_track(self, stream, label, offset, span):
        self.start, self.span, self.label = offset, span, label
        self.completed = 0
        self.total = 0
        fragments = stream.get("fragments")
        if stream.get("protocol") == "http_dash_segments" and isinstance(
            fragments, list
        ):
            self.total = len(fragments)

    def check(self, stream, path):
        # Never compare against filesize_approx, especially for HLS.
        if stream.get("filesize") and path.stat().st_size != stream["filesize"]:
            maintenance.diagnostic("download", "size-mismatch")
            raise Problem(
                tr("The downloaded file size differs from the expected size.")
            )
        # HLS can report one extra completed fragment for its init segment.
        if self.total and self.completed < self.total:
            maintenance.diagnostic("download", "missing-fragments")
            raise Problem(tr("Some media fragments are missing."))

    def __call__(self, event):
        if event.get("fragment_count"):
            self.total = max(self.total, event["fragment_count"])
        if event.get("fragment_index"):
            self.completed = max(self.completed, event["fragment_index"])
        if event.get("status") != "downloading" or time.monotonic() - self.last < 0.25:
            return
        self.last = time.monotonic()
        done = event.get("downloaded_bytes", 0)
        size = event.get("total_bytes") or event.get("total_bytes_estimate") or 0
        emit(
            progress=self.start + self.span * min(1, done / size if size else 0),
            message=self.label + f"  {done / 1048576:.1f} MB",
        )


def save(ydl, meter, info, video, audio, folder):
    with maintenance.staging(folder) as directory:
        paths = []
        for stream, label, offset, span in (
            (video, tr("Downloading video"), 0.04, 0.58),
            (audio, tr("Downloading audio"), 0.62, 0.14),
        ):
            meter.start_track(stream, label, offset, span)
            emit(message=label, progress=offset)
            ext = stream["ext"]
            if ext not in ("webm", "mp4", "m4a"):
                raise Problem(tr("Unsupported container format."))
            path = Path(directory) / f"{len(paths)}.{ext}"
            data = {
                field: info[field]
                for field in (
                    "id",
                    "title",
                    "duration",
                    "extractor",
                    "extractor_key",
                    "webpage_url",
                )
                if field in info
            }
            data.update(stream)
            ok, _ = ydl.dl(str(path), data)
            if not ok or not path.is_file() or path.stat().st_size < 1:
                raise Problem(tr("Download incomplete."))
            meter.check(stream, path)

            paths.append(path)
        out = Path(directory) / "verified.mkv"
        hashes = merge(*paths, out, codec(video), info.get("duration"), video)
        path = publish(out, folder, info.get("title") or info["id"], info["id"])
        emit(path=str(path), **hashes)


def failure_category(message):
    text = str(message).lower()
    for pattern, label in (
        ("403", "http-403"),
        ("429", "http-429"),
        ("sign in", "sign-in"),
        ("unavailable", "unavailable"),
        ("timed out", "timeout"),
        ("timeout", "timeout"),
        ("fragment", "fragment"),
        ("certificate", "certificate"),
        ("javascript", "javascript"),
    ):
        if pattern in text:
            return label
    return "unclassified"


def explain(error):
    maintenance.diagnostic(
        "worker", type(error).__name__, getattr(error, "errno", 0) or 0
    )
    if isinstance(error, Problem):
        return str(error)
    if isinstance(error, PermissionError):
        return tr("Check write access to the destination folder.")
    if isinstance(error, OSError) and error.errno == 28:
        return tr("The destination has insufficient disk space.")
    message = str(error).lower()
    if "sign in" in message or "login" in message or "bot" in message:
        return tr("YouTube requires sign-in verification. Check your account settings.")
    if "403" in message:
        return tr("YouTube denied the request (403).")
    if "private" in message or "unavailable" in message:
        return tr("The video is private or unavailable.")
    if "timeout" in message or "timed out" in message:
        return tr("The connection timed out.")
    return (
        tr("Download failed. Check your connection and video availability.")
        if isinstance(error, yt_dlp.utils.DownloadError)
        else tr("Processing failed ({error}).").format(error=type(error).__name__)
    )


def main(req):
    set_language(req.get("language", "en"))
    maintenance.enabled = bool(req.get("diagnostics"))
    playlist = req["playlist"]
    url = normalize(req["url"], playlist)
    folder = Path(req["folder"])
    if not folder.is_dir():
        raise Problem(tr("Choose a valid destination folder."))
    if req["download"]:
        maintenance.cleanup(folder)
    for tool in ("ffmpeg", "ffprobe", "deno"):
        if not shutil.which(tool):
            raise Problem(tr("Could not find {tool}.").format(tool=tool))
    meter = Meter()
    opts = dict(
        quiet=True,
        no_warnings=False,
        noprogress=True,
        logger=Diagnostics(),
        progress_hooks=[meter],
        noplaylist=True,
        extract_flat="in_playlist",
        socket_timeout=18,
        retries=2,
        fragment_retries=2,
        skip_unavailable_fragments=False,
        ignoreerrors=False,
        overwrites=False,
        js_runtimes={"deno": {}},
        cachedir=False,
    )
    if req.get("accountFile"):
        # Explicit local user selection only. yt-dlp handles its own file format.
        selected = Path(req["accountFile"])
        if not selected.is_file():
            raise Problem(tr("The selected sign-in file is unavailable."))
        opts["cookiefile"] = str(selected)
    elif req.get("settings"):
        # Only the local user's existing yt-dlp authentication setting is delegated to yt-dlp.
        try:
            from yt_dlp.utils import Config

            args = Config.read_file(req["settings"])
            cfg, _ = yt_dlp.options.create_parser().parse_args(args)
            if not cfg.cookiefile or not Path(cfg.cookiefile).expanduser().is_file():
                raise ValueError()
            opts["cookiefile"] = str(Path(cfg.cookiefile).expanduser())
        except (Exception, SystemExit):
            raise Problem(tr("This yt-dlp config has no supported sign-in settings."))
    with Reader(opts) as ydl:
        if playlist:
            emit(message=tr("Checking playlist…"))
            entries = ydl.extract_info(url, download=False).get("entries", [])
            urls = list(
                dict.fromkeys(
                    watch(e["id"])
                    for e in entries
                    if e and re.fullmatch("[A-Za-z0-9_-]{11}", e.get("id") or "")
                )
            )
            if not urls:
                raise Problem(tr("No available videos in this playlist."))
        else:
            urls = [url]
        count = 0
        for index, item in enumerate(urls, 1):
            emit(
                index=index,
                total=len(urls),
                progress=0.01,
                title=item.split("=")[-1],
                message=tr("Checking formats…"),
                normal="",
                premium="",
                audio="",
                variants="",
                vhash="",
                ahash="",
            )
            stage = "formats"
            try:
                info = ydl.extract_info(item, download=False)
                video, audio = choose(info, req["preference"])
                stage = "save"
                if req["download"]:
                    save(ydl, meter, info, video, audio, folder)
                count += 1
                emit(
                    progress=1,
                    message=tr("Saved. Both tracks match after MKV muxing.")
                    if req["download"]
                    else tr("1080p Premium found"),
                    passed=True,
                )
            except Exception as e:
                maintenance.diagnostic(stage, type(e).__name__)
                emit(message=explain(e), passed=False)
        emit(done=True, count=count, total=len(urls))


if __name__ == "__main__":

    def cancel(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, cancel)
    try:
        main(json.loads(sys.stdin.readline()))
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:
        emit(error=explain(e))
        sys.exit(1)
