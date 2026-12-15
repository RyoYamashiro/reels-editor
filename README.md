# reels-editor 🎬

撮った動画を Instagram リール用に編集するプロジェクト。

## 必要なもの
- ffmpeg / ffprobe（libass 入り）
- Node.js ＋ Playwright（図解PNGの作成用）
- Python ＋ faster-whisper（文字起こし用、`pip install faster-whisper`）

## 使い方
```bash
# 1. 素材を input/ に入れる
# 2. 素材情報を確認
scripts/probe.sh input/clip.mp4
# 3. リール仕様（1080x1920 / 30fps）に変換
scripts/to_reels.sh input/clip.mp4
# 4. 文字起こし → 字幕（subtitles/clip.ass）を作る
python3 scripts/transcribe.py output/clip_reels.mp4
# 5. 図解を作って重ねる
node scripts/render_figure.js figures/example_steps.json
scripts/overlay_figure.sh output/clip_reels.mp4 work/example_steps.png 1 3.5
```

## 構成
```
input/      元素材
work/       中間ファイル
output/     完成品
subtitles/  字幕 (.srt / .ass)
assets/     fonts / bgm / sfx / overlays
config/     reels.yaml（書き出し仕様）
templates/  図解テンプレート (steps / compare / number)
figures/    図解データ (JSON)
scripts/    編集スクリプト
.claude/    Claude Code のプラグイン・設定（今後追加）
```

## フォント
`assets/fonts/NotoSansCJKjp-Black.otf` は SIL Open Font License 1.1（`assets/fonts/OFL.txt`）。
