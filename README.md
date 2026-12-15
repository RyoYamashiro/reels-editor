# reels-editor 🎬

撮った動画を Instagram リール用に編集するプロジェクト。

## 必要なもの
- ffmpeg / ffprobe

## 使い方
```bash
# 1. 素材を input/ に入れる
# 2. 素材情報を確認
scripts/probe.sh input/clip.mp4
# 3. リール仕様（1080x1920 / 30fps）に変換
scripts/to_reels.sh input/clip.mp4
```

## 構成
```
input/      元素材
work/       中間ファイル
output/     完成品
subtitles/  字幕 (.srt / .ass)
assets/     fonts / bgm / sfx / overlays
config/     reels.yaml（書き出し仕様）
scripts/    編集スクリプト
.claude/    Claude Code のプラグイン・設定（今後追加）
```
