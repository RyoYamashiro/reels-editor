#!/usr/bin/env python3
"""無音・フィラーをカットする（テンポ速め）

文字起こしの単語タイミング（work/<名前>.words.json）を使って、しゃべっている所だけ残す。
words.json がなければ、先に scripts/transcribe.py を自動で実行する。

使い方:
  python3 scripts/cut_silence.py output/clip_reels.mp4 [--dry-run]

出力:
  work/<名前>_cut.mp4      カット済み動画
  work/<名前>.cuts.json    残した区間のリスト（確認・手直し用）

設定は config/reels.yaml の cut:
  silence_min_sec  これ以上の無音はカット
  padding_sec      残す区間の前後の余白（言葉の頭・語尾を切らないため）
  remove_fillers   削るフィラー
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FADE = 0.01  # カットのつなぎ目のプチッ音を消す、ごく短いフェード（秒）


def probe_duration(path: str) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", path], check=True, capture_output=True, text=True).stdout
    return float(out.strip())


def norm(word: str) -> str:
    return re.sub(r"[\s。、！？!?,.・…]", "", word)


def keep_ranges(words, fillers, silence_min, pad, duration):
    """しゃべっている区間（フィラー以外）をまとめて、前後に余白をつける"""
    speech = [(w["start"], w["end"]) for w in words if norm(w["word"]) and norm(w["word"]) not in fillers]
    if not speech:
        return []
    merged = [list(speech[0])]
    for s, e in speech[1:]:
        if s - merged[-1][1] < silence_min:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    ranges = [[max(0.0, s - pad), min(duration, e + pad)] for s, e in merged]
    out = [ranges[0]]
    for s, e in ranges[1:]:  # 余白で重なった区間はつなげる
        if s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return [(round(s, 3), round(e, 3)) for s, e in out]


def silences(path: str, db: float, min_sec: float):
    """ffmpeg silencedetect で無音区間を取る"""
    log = subprocess.run(["ffmpeg", "-v", "info", "-i", path, "-af", f"silencedetect=n={db}dB:d={min_sec}",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    return list(zip(starts, ends + [float("inf")] * (len(starts) - len(ends))))


MAX_EXTEND = 1.0  # 端を伸ばすのは最大1秒まで（雑音を拾いすぎないため）


def in_silence(t, sil):
    return any(ss <= t <= se for ss, se in sil)


def snap(s, e, sil, pad):
    """区間の端が音のある所で終わっていたら、音が途切れる所まで伸ばす（語尾・語頭の切れ防止）"""
    if not in_silence(e, sil):
        nxt = [ss for ss, _ in sil if ss > e]
        e = min(nxt[0] + pad if nxt else e + MAX_EXTEND, e + MAX_EXTEND)
    if not in_silence(s, sil):
        prv = [se for _, se in sil if se < s]
        s = max(prv[-1] - pad if prv else s - MAX_EXTEND, s - MAX_EXTEND)
    return s, e


def refine(ranges, sil, pad, duration):
    """Whisper のタイミングのズレを、実際の音量で補正する
    1. 端を実際に音がある所まで伸ばす  2. 無音の部分を区間から外す  3. 重なりをつなぐ"""
    out = []
    for s, e in ranges:
        s, e = snap(s, e, sil, pad)
        pieces = [[max(0.0, s), min(duration, e)]]
        for ss, se in sil:
            ss2, se2 = ss + pad, se - pad  # 無音の端は余白ぶん残す
            if se2 <= ss2:
                continue
            nxt = []
            for a, b in pieces:
                if se2 <= a or ss2 >= b:
                    nxt.append([a, b])
                    continue
                if ss2 > a:
                    nxt.append([a, ss2])
                if se2 < b:
                    nxt.append([se2, b])
            pieces = nxt
        out += [[a, b] for a, b in pieces if b - a >= 0.15]
    out.sort()
    merged = []
    for a, b in out:
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [(round(a, 3), round(b, 3)) for a, b in merged]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--dry-run", action="store_true", help="区間だけ出して、動画は書き出さない")
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / "config/reels.yaml").read_text())
    cut, v, a = cfg["cut"], cfg["video"], cfg["audio"]
    src = Path(args.input)
    name = src.stem
    words_path = ROOT / "work" / f"{name}.words.json"

    if not words_path.exists():
        print("📝 先に文字起こしするね")
        subprocess.run([sys.executable, str(ROOT / "scripts/transcribe.py"), str(src)], check=True)

    words = json.loads(words_path.read_text())
    duration = probe_duration(str(src))
    fillers = {norm(f) for f in cut["remove_fillers"]}
    ranges = keep_ranges(words, fillers, cut["silence_min_sec"], cut["padding_sec"], duration)
    sil = silences(str(src), cut.get("silence_db", -35), cut["silence_min_sec"])
    ranges = refine(ranges, sil, cut["padding_sec"], duration)
    if not ranges:
        raise SystemExit("⚠️ 残す区間がなかったよ")

    removed_fillers = [w["word"] for w in words if norm(w["word"]) in fillers]
    kept = sum(e - s for s, e in ranges)
    cuts_path = ROOT / "work" / f"{name}.cuts.json"
    cuts_path.write_text(json.dumps({"source": str(src), "duration": duration, "keep": ranges,
                                     "removed_fillers": removed_fillers}, ensure_ascii=False, indent=1))

    print(f"✂️ {duration:.1f}秒 → {kept:.1f}秒（{duration - kept:.1f}秒カット / 区間{len(ranges)}個）")
    if removed_fillers:
        print(f"   削ったフィラー: {' '.join(removed_fillers)}")
    print(f"   区間リスト: work/{cuts_path.name}")
    if args.dry_run:
        return

    # 区間ごとに切り出して concat でつなぐ
    parts, labels = [], []
    for i, (s, e) in enumerate(ranges):
        d = e - s
        parts.append(f"[0:v]trim={s}:{e},setpts=PTS-STARTPTS[v{i}];")
        parts.append(f"[0:a]atrim={s}:{e},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d={FADE},afade=t=out:st={max(0, d - FADE):.3f}:d={FADE}[a{i}];")
        labels.append(f"[v{i}][a{i}]")
    parts.append(f"{''.join(labels)}concat=n={len(ranges)}:v=1:a=1[v][a]")
    script = ROOT / "work" / f"{name}.cut_filter.txt"
    script.write_text("\n".join(parts))

    out = ROOT / "work" / f"{name}_cut.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-i", str(src), "-filter_complex_script", str(script),
        "-map", "[v]", "-map", "[a]",
        "-c:v", v["codec"], "-preset", v["preset"], "-crf", str(v["crf"]), "-pix_fmt", v["pix_fmt"],
        "-r", str(v["fps"]), "-c:a", a["codec"], "-b:a", a["bitrate"], "-ar", str(a["sample_rate"]),
        "-movflags", "+faststart", str(out)], check=True)
    script.unlink()
    print(f"✅ 書き出し完了: work/{out.name}（{probe_duration(str(out)):.1f}秒）")
    print("   字幕はカット後の動画で作り直してね: python3 scripts/transcribe.py work/" + out.name)


if __name__ == "__main__":
    main()
