# XeFM CD Audio

XeFM 1.18.0 用の拡張機能です。ローカルの CUE 内蔵 FLAC を読み取り専用の仮想フォルダーとして開き、曲別 WAV のコピーとバックグラウンド再生ができます。**CD のリッピングは未実装です。**

## 依存関係

- XeFM 1.18.0 以降
- PATH 上の `metaflac` と `flac`（FLAC ツール）、`mpv`（再生）
- Python の追加パッケージは不要

CD リッピングの候補である [cdrdao](https://github.com/cdrdao/cdrdao) は Windows、Linux、macOS のドライブを扱え、デジタル音声を読み取れますが、本拡張には組み込んでいません。実ドライブ、読み取り精度、ギャップ、混在 CD、メタデータなどの検証が必要です。FFmpeg が存在するだけでは CD を読み取れるとは限りません。

## 利用方法

`xefm ext check github:SinisterSoftware/xefm-cd-audio` で内容を確認し、`xefm ext install github:SinisterSoftware/xefm-cd-audio` でインストールできます。ローカルからの場合は GitHub の指定をディレクトリーに置き換えてください。インストール後、XeFM の **ツール → 設定を再読み込み** または再起動を行ってください。

1. ローカルの FLAC にカーソルを置き、ファイル／コンテキストメニューの **Browse FLAC tracks**（または `cd_audio.open`）を実行します。
2. 表示された曲を XeFM の通常のコピー操作で取り出せます。出力は元の音声を再圧縮しない PCM WAV です。読み込み時に一時ファイルを作成するため、空き容量と処理時間が必要です。サイズ表示は不明（0）です。
3. アルバムの FLAC または仮想フォルダーの曲にカーソルを置き、**Play CD Audio**（`cd_audio.play`）を実行します。タスクをバックグラウンドに移して操作を続けられます。**Stop CD Audio**（`cd_audio.stop`）またはタスクのキャンセルで停止します。再生には mpv が別プロセスで動作し、エラーはタスク終了時に通知されます。曲の終了設定が変わらないよう、mpv のユーザー設定は読み込みません。

`CUESHEET` Vorbis コメント、または FLAC 標準の CUESHEET メタデータブロックを読みます。両方ある場合は曲名を保持できるコメントを優先します。ブロックには曲名がないため `Track 01` 等になります。単一ファイル・音声トラックのみを対象とし、区間は各 `INDEX 01` から次の `INDEX 01`（最終曲は末尾）までです。最初の `INDEX 01` より前は含まれず、後続曲の `INDEX 00` は前の曲に含まれます。複数ファイル、データトラック、リモートファイルは対象外です。

仮想フォルダーの URI フック、メニュー、依存関係、更新情報、`run_task` は XeFM の Preview API であり、将来変更される可能性があります。一般の FLAC を自動的に横取りしないため、明示的に開いてください。

## バージョンと更新

更新元は `github:SinisterSoftware/xefm-cd-audio` です。リポジトリのルートに `xefm-extension.toml` を置き、公開時はその `version` と一致するルートタグを使います（例: `0.1.0` に対して `v0.1.0`）。次の更新はインストール済みのバージョンより大きい番号にし、対応する `v<version>` タグを公開します。GitHub Releases の作成は不要です。

`xefm ext outdated cd-audio` で確認し、`xefm ext upgrade cd-audio` で更新できます。更新後は XeFM の **ツール → 設定を再読み込み** または再起動を行ってください。

## 検証

XeFM の Python 環境から `python -m unittest discover -s tests` を実行します。実際の FLAC コマンドを使うテストには上記ツールが必要です。`xefm try --ext <ディレクトリー> --keys <操作スクリプト>` による画面検証には別途 `quality-loop[tui]` が必要です。
