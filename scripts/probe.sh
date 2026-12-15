#!/usr/bin/env bash
# 素材の解像度・fps・長さ・回転情報を確認する
# 使い方: scripts/probe.sh input/clip.mp4
set -euo pipefail
f="${1:?動画ファイルを指定してね}"
ffprobe -v error -select_streams v:0 \
  -show_entries stream=width,height,r_frame_rate,codec_name:stream_side_data=rotation:format=duration \
  -of default=noprint_wrappers=1 "$f"
