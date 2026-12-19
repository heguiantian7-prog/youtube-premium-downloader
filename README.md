# youtube premium downloader

English · [日本語](README.ja.md) · [Download for macOS](https://github.com/heguiantian7-prog/youtube-premium-downloader/releases/latest)

Save **1080p Premium (enhanced bitrate)** video and audio to MKV without re-encoding. Check one video or a playlist. If no eligible stream is available, the app skips the video. There is no fallback to standard 1080p.

![English format comparison with sample data](docs/en.png)

*Example data for a widescreen video. Displayed bitrates are estimates.*

## Install

The universal app targets macOS 14 and later on Apple silicon and Intel. Install Python 3.11 or newer with pip, FFmpeg (including FFprobe) and Deno. The app looks in the usual Homebrew locations and /usr/bin.

```sh
brew install python ffmpeg deno
```

Download the ZIP and SHA256SUMS.txt from the same release. In their folder, run `shasum -a 256 -c SHA256SUMS.txt` to check the archive. Unzip it and move the app to Applications. The binary is ad hoc signed and has no Apple notarization. macOS may block it. You can also build locally.

## Check and save

1. Choose **Video** or **Playlist**, paste the URL and click **Check formats**. Video mode processes just one item, even for links containing a playlist ID.
2. **Auto** ranks eligible streams by estimated bitrate. Choose **VP9** or **AV1** to give that codec priority. The standard stream is shown for comparison only.
3. Choose a folder and click **Save** or **Save playlist**. The app checks availability again and preserves existing files. Allow at least twice the final file size for temporary storage.
4. Open **Results** for saved files, track hashes and reasons for skipped items.

Start signed out. Availability depends on the video and account. If needed, the gear menu accepts your own existing local Netscape-format `cookies.txt` or a yt-dlp config referencing it via `--cookies`. Selection lasts until you quit. No browser data is imported automatically. Keep sign-in files private and out of bug reports.

The interface follows the macOS language preference, with English as the fallback. To test Japanese, quit the app and launch it with `open -a "youtube premium downloader" --args -AppleLanguages '(ja)'`.

## Selection and checks

- The video must fit within 1920 × 1080 in either orientation and reach at least one edge. Cropped 1920 × 804 and portrait 1080 × 1920 can qualify. The app never saves 1440p, 4K or 8K streams. A link offering multiple resolutions still needs an eligible 1080p Premium stream.
- VP9 IDs 356 and 616 and AV1 ID 721 are recognized. A new numeric ID needs an explicit Premium label from yt-dlp and a supported codec. Known standard IDs, conflicting labels, live streams and formats marked as DRM-protected are excluded. Bitrate alone never qualifies a stream.
- Missing fragments abort the download. The app checks exact sizes, fragment counts and durations when reported, then decodes the downloaded tracks to detect errors. This can take time. These checks cannot establish byte identity with the remote source.
- FFmpeg copies the encoded tracks into MKV. SHA-256 compares the compressed video and audio payloads separately **before and after muxing**. A mismatch stops the save. This comparison excludes timestamps, color tags, HDR metadata and other container data.

## Maintenance

**Update yt-dlp** in the gear menu installs stable packages from PyPI under the current user's Library/Application Support/YouTubePremiumDownloader. The app checks imports before activating an update. **Use bundled version** switches back. Neither action modifies the signed app.

**Write diagnostic log** is off by default. It records event categories, timestamps and error codes in `~/Library/Logs/YouTubePremiumDownloader/events.log`. It omits raw command output, URLs and sign-in data. On launch and before downloads, the app checks the destination for inactive, marked staging folders older than 24 hours. Unmarked folders from older versions are left alone.

## Build and test

Install Xcode Command Line Tools and the dependencies above, then run

```sh
git clone https://github.com/heguiantian7-prog/youtube-premium-downloader.git
cd youtube-premium-downloader
./build.sh
./tools/test.sh
```

The default destination is `~/Applications`. Set `APP_DIR` for both commands to choose another directory. The build refuses to replace an unrelated app. Each build installs the versions in `requirements.txt` from scratch and ignores any old vendor directory. Change the pins and rebuild to update the bundled versions. The tests use local media fixtures and require no account.

Only save videos you have permission to download. This independent project is unaffiliated with YouTube.
