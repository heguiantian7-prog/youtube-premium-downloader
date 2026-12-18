# youtube premium downloader

English · [日本語](README.ja.md)

A SwiftUI app for macOS that saves **1080p Premium (enhanced bitrate)** video with audio in an MKV file. If the Premium stream is unavailable, the app skips that video. It never substitutes standard 1080p.

Use it only for videos you have permission to download. This independent project is unaffiliated with YouTube.

## Build and install

Use an Apple Silicon Mac running macOS 27 or later with Xcode Command Line Tools and Homebrew installed under `/opt/homebrew`.

```sh
brew install python@3.14 ffmpeg deno
git clone https://github.com/heguiantian7-prog/youtube-premium-downloader.git
cd youtube-premium-downloader
./build.sh
open "$HOME/Applications/youtube premium downloader.app"
```

The build installs [yt-dlp](https://github.com/yt-dlp/yt-dlp) and its Python dependencies into the app and signs it locally. Keep Python 3.14, Deno, FFmpeg and FFprobe installed. To use a different install folder, run `APP_DIR="$HOME/Applications/Video" ./build.sh`.

The interface follows your macOS language preference. English is the fallback. To launch in English on a Japanese Mac, quit the app first, then run the following command.

```sh
open "$HOME/Applications/youtube premium downloader.app" --args -AppleLanguages '(en)'
```

## Check and save a video

1. Choose **Video** or **Playlist** and paste a YouTube URL. Video mode processes one video even if its URL contains a playlist ID.
2. Click **Check formats** to compare the detected Premium and standard streams. Bitrates are estimates. **Auto** prefers the highest estimated Premium bitrate. Choosing VP9 or AV1 gives that codec priority among eligible Premium formats.
3. Choose a destination or keep `~/Downloads`. Click **Save** or **Save playlist**. The app checks availability again before downloading.
4. Open **Results** to see the SHA-256 hashes, find saved files, or see why an item was skipped.

The app starts signed out. The gear menu lets you select your own existing yt-dlp configuration for the current session. Only its local `--cookies` file setting is supported. The app does not import browser data automatically. Keep sign-in files private.

## What qualifies

| Video codec | Recognized YouTube format IDs |
| --- | --- |
| VP9 | 356, 616 |
| AV1 | 721 |

The video stream must be 1080 pixels high. The app excludes formats marked as DRM-protected. A 4K or 8K stream is never saved. If a video offers multiple resolutions, only an eligible Premium stream can be selected. Availability varies by video and account.

## What verification covers

[FFmpeg](https://ffmpeg.org/) copies the encoded tracks into MKV without re-encoding. The app compares SHA-256 hashes of the compressed video and audio payloads separately before and after merging. A mismatch stops the save. Existing files are preserved.

The comparison covers the downloaded tracks. It does not validate the uploader's original, timestamps, color tags, HDR metadata, or other container data. Allow roughly twice the final file size for temporary storage.

## Tests

After building, run the tests from the repository root. They use local fixtures and require no YouTube account.

```sh
/opt/homebrew/bin/python3.14 -B -m unittest discover -v
```
