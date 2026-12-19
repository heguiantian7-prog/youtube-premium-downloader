#!/bin/zsh
# Exercise the source with exactly the same packages as the built app.
set -euo pipefail
cd "$(dirname "$0")/.."
app="${APP_DIR:-$HOME/Applications}/youtube premium downloader.app"
resources="$app/Contents/Resources"
if [[ ! -e "$resources/vendor/yt_dlp/__init__.py" ]]; then
    echo "Build the app first with ./build.sh and use the same APP_DIR." >&2
    exit 1
fi
codesign --verify --deep --strict "$app"
archs="$(lipo -archs "$app/Contents/MacOS/youtube premium downloader")"
[[ "$archs" == *arm64* && "$archs" == *x86_64* ]] || exit 1
plutil -lint Info.plist en.lproj/*.strings ja.lproj/*.strings
tmp="$(mktemp -d)"
trap '/bin/rm -r -- "$tmp"' EXIT
cp ./*.py "$tmp/"
cp -R ja.lproj "$tmp/"
ln -s "$resources/vendor" "$tmp/vendor"
cd "$tmp"
"${PYTHON:-python3}" -B -m unittest discover -v
