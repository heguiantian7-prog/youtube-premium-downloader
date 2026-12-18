#!/bin/zsh
set -eu
cd "$(dirname "$0")"
name='youtube premium downloader'
app="${APP_DIR:-$HOME/Applications}/$name.app"
if [[ -e "$app" && "$(plutil -extract CFBundleIdentifier raw "$app/Contents/Info.plist")" != io.github.heguiantian7-prog.YouTubePremiumDownloader ]]; then exit 1; fi
if [[ ! -d vendor/yt_dlp ]]; then
/opt/homebrew/bin/python3.14 -m pip install --only-binary=:all: --no-compile --target vendor 'yt-dlp[default]==2026.12.12'
fi
swift icon.swift
iconutil -c icns Downloader.iconset
swiftc -swift-version 5 -parse-as-library App.swift -o Downloader
mkdir -p "$app/Contents/"{MacOS,Resources}
cp Downloader "$app/Contents/MacOS/$name"
cp Info.plist "$app/Contents/"
cp engine.py Downloader.icns "$app/Contents/Resources/"
cp -R en.lproj ja.lproj "$app/Contents/Resources/"
ditto vendor "$app/Contents/Resources/vendor"
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
