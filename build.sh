#!/bin/zsh
set -euo pipefail
cd "$(dirname "$0")"

name='youtube premium downloader'
dest="${APP_DIR:-$HOME/Applications}"
app="$dest/$name.app"
bundle_id="$(plutil -extract CFBundleIdentifier raw Info.plist)"
if [[ -e "$app" ]]; then
    installed_id="$(plutil -extract CFBundleIdentifier raw "$app/Contents/Info.plist" 2>/dev/null || true)"
    if [[ "$installed_id" != "$bundle_id" || -L "$app" ]]; then
        echo "Cannot replace $app (expected $bundle_id, found ${installed_id:-unknown}). Choose a different APP_DIR." >&2
        exit 1
    fi
fi
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
python=""
for cmd in "${PYTHON:-python3}" python3.{15,14,13,12,11}; do
    if "$cmd" -IB -c 'import pip,sys; sys.exit(sys.version_info < (3,11))' 2>/dev/null; then
        python="$cmd"
        break
    fi
done
if [[ -z "$python" ]]; then
    echo "Install Python 3.11 or newer with pip, or set PYTHON to its executable." >&2
    exit 1
fi
mkdir -p "$dest"
stage="$(mktemp -d "$dest/.ypd-build.XXXXXXXX")"
trap 'if [[ ! -e "$stage/previous" ]]; then /bin/rm -r -- "$stage"; fi' EXIT
contents="$stage/$name.app/Contents"
resources="$contents/Resources"
mkdir -p "$contents/MacOS" "$resources"
"$python" -IB -m pip --isolated install --disable-pip-version-check --no-compile \
    --only-binary=:all: --no-deps --target "$stage/packages" -r requirements.txt
mkdir "$resources/vendor"
cp -R "$stage"/packages/{yt_dlp,yt_dlp_ejs,certifi,*.dist-info} "$resources/vendor/"
swift icon.swift
iconutil -c icns Downloader.iconset
for arch in arm64 x86_64; do
    swiftc -swift-version 5 -parse-as-library -target "$arch-apple-macosx14.0" App.swift -o "$stage/$arch"
done
lipo -create "$stage/arm64" "$stage/x86_64" -output "$contents/MacOS/$name"
cp Info.plist "$contents/"
cp -R engine.py maintenance.py runtime.py Downloader.icns en.lproj ja.lproj "$resources/"
touch "$resources/runtime-enabled"
"$python" -IB -c 'import sys;sys.path.insert(0,sys.argv[1]);import runtime;print("Bundled yt-dlp",runtime.check(runtime.BUNDLED))' "$resources"
codesign --force --sign - "$stage/$name.app"
codesign --verify --deep --strict "$stage/$name.app"
if [[ -e "$app" ]]; then mv "$app" "$stage/previous"; fi
if ! mv "$stage/$name.app" "$app"; then
    if [[ -e "$stage/previous" ]]; then mv "$stage/previous" "$app"; fi
    exit 1
fi
if [[ -e "$stage/previous" ]]; then /bin/rm -r -- "$stage/previous"; fi
echo "Installed $app"
