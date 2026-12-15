#!/usr/bin/env bash
# 任意の動画を リール仕様（1080x1920 / 30fps / H.264 + AAC）に変換する
# 横動画は中央クロップで縦に。
# 使い方: scripts/to_reels.sh input/clip.mp4 [output/clip_reels.mp4]
set -euo pipefail
in="${1:?入力動画を指定してね}"
name="$(basename "${in%.*}")"
out="${2:-output/${name}_reels.mp4}"
mkdir -p "$(dirname "$out")"

ffmpeg -y -i "$in" \
  -vf "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,setsar=1" \
  -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p \
  -c:a aac -b:a 192k -ar 48000 \
  -movflags +faststart \
  "$out"
echo "✅ 書き出し完了: $out"
