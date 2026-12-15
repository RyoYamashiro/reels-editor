#!/usr/bin/env bash
# 図解PNGを指定の時間だけ動画に重ねる（ポップイン 120%→100% / 150ms）
# 置き場所は字幕の上の「図解エリア」（中心 y=700）
# 使い方: scripts/overlay_figure.sh 入力.mp4 図.png 開始秒 終了秒 [出力.mp4]
set -euo pipefail
in="${1:?入力動画}"; fig="${2:?図解PNG}"; start="${3:?開始秒}"; end="${4:?終了秒}"
out="${5:-work/$(basename "${in%.*}")_fig.mp4}"
mkdir -p "$(dirname "$out")"
dur=$(python3 -c "print(float('$end')-float('$start'))")
cy=700   # 図解エリアの中心（config/reels.yaml の figure.center_y）

ffmpeg -y -i "$in" -loop 1 -t "$dur" -i "$fig" -filter_complex "
[1:v]format=rgba,scale=w='trunc(iw*if(lt(t,0.15),1.2-0.2*t/0.15,1)/2)*2':h=-2:eval=frame,
     setpts=PTS+${start}/TB[f];
[0:v][f]overlay=x='(W-w)/2':y='${cy}-h/2':eof_action=pass:enable='between(t,${start},${end})'[v]" \
  -map "[v]" -map 0:a? -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a copy \
  -movflags +faststart "$out"
echo "✅ 図解を重ねたよ: $out"
