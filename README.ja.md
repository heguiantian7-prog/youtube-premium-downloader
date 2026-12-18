# youtube premium downloader

[English](README.md) · 日本語

YouTube の 1080p Premium 映像を選び、音声と一緒に MKV に保存する非公式の macOS アプリです。結合前後の映像と音声を SHA-256 で照合します。保存が許可されている動画にお使いください。

## インストール

Apple Silicon 搭載の Mac、macOS 27 以降、Xcode Command Line Tools、Homebrew（`/opt/homebrew`）が必要です。

```sh
brew install python@3.14 ffmpeg deno
git clone https://github.com/heguiantian7-prog/youtube-premium-downloader.git
cd youtube-premium-downloader
./build.sh
```

初回ビルド時に Python の依存パッケージを取得し、アプリを `~/Applications` にインストールします。

## 表示言語

macOS の言語設定に合わせて英語または日本語で表示します。日本語環境で英語版を使うには、アプリを終了し、次のコマンドで起動します。

```sh
open "$HOME/Applications/youtube premium downloader.app" --args -AppleLanguages '(en)'
```

## 使い方

1. ~/Applications にある「youtube premium downloader」を起動します。
2. 初期状態は未ログインです。本人の既存の yt-dlp ログイン設定を利用する場合は右上の歯車で yt-dlp の設定ファイルを選択します。対応するのはローカルファイルを参照する --cookies 設定のみです。アプリ内に Google ログイン画面はなく、ブラウザからの自動取得は行いません。設定の選択はアプリ終了時に解除されます。認証情報を他人と共有しないでください。
3. 動画または再生リストの URL を貼り付け「形式を確認」を押します。再生リストの場合は上部の「再生リスト」を選びます。動画モードでは URL にリストが含まれていても対象は1本です。
4. 「保存」または「一括保存」を押すと各動画の配信形式を再確認します。保存先の初期値は ~/Downloads です。「結果」からファイルやハッシュを確認できます。

## 選択と検証

- 対象は既知の 1080p Premium 映像 ID 356・616（VP9）と 721（AV1）です。映像の高さが 1080 ピクセル以外の形式と、Premium 版か判別できない形式はスキップします。Premium 会員でも利用できる形式は動画や環境により変わります。
- 自動選択は取得できた候補の推定ビットレート順です。形式を指定すると該当コーデックを優先します。音声は言語の優先度と DRC の有無、ビットレートに基づいて別に選びます。
- FFmpeg のストリームコピーで MKV に結合します。映像と音声それぞれの圧縮パケット本体の SHA-256 を結合前後で比較します。コンテナ、色空間や HDR のタグ、タイムスタンプ、配信元の原本との一致は検証しません。
- 一時ファイルは保存先フォルダ内に作ります。空き容量は完成サイズの約2倍以上確保してください。既存ファイルは上書きしません。
- 通常の 1080p しか検出できない場合、設定が利用できない場合、照合失敗時には通常版で代用しません。

## 開発

Homebrew 版 Python 3.14、Deno、FFmpeg、FFprobe を使用します。yt-dlp 2026.12.12 と Python 依存パッケージはアプリに同梱しています。

テストはプロジェクト内で以下を実行します。外部アカウントは不要です。

```sh
/opt/homebrew/bin/python3.14 -B -m unittest discover -v
```

アプリを終了後、プロジェクト内で ./build.sh を実行すると SwiftUI アプリを再ビルドし、~/Applications にローカル署名でインストールします。
