#!/usr/bin/env python3
"""動画/音声を文字起こしして、字幕ファイルを作る（faster-whisper）

使い方:
  python3 scripts/transcribe.py input/clip.mp4 [--model large-v3-turbo]

出力:
  work/<名前>.words.json   単語ごとのタイミング（カット編集用）
  subtitles/<名前>.srt     プレーンな字幕
  subtitles/<名前>.ass     config/reels.yaml のスタイル＋ポップイン付き字幕
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

import numpy as np

import yaml
from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parent.parent
BREAK_CHARS = "。、！？!?,."
STRIP_CHARS = "。、,."  # テロップでは句読点を消す


def load_audio(path: str, sr: int = 16000) -> np.ndarray:
    """ffmpeg で 16kHz モノラルの音声を読み込む（PyAV のバージョン差を避けるため）"""
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"],
        check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32)


def hex_to_ass(hex_color: str) -> str:
    """#RRGGBB → ASS の &H00BBGGRR"""
    h = hex_color.lstrip("#")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def fmt_srt(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def fmt_ass(t: float) -> str:
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def build_captions(words, max_chars, max_lines, gap_sec):
    """単語を「1テロップ = 最大 max_lines 行 × max_chars 文字」にまとめる"""
    limit = max_chars * max_lines
    caps, cur = [], []

    def flush():
        if cur:
            caps.append(list(cur))
            cur.clear()

    for i, w in enumerate(words):
        text_len = sum(len(x["word"]) for x in cur)
        if cur and (text_len + len(w["word"]) > limit or w["start"] - cur[-1]["end"] > gap_sec):
            flush()
        cur.append(w)
        if w["word"].strip()[-1:] in "。！？!?":
            flush()
    flush()
    return caps


def wrap(text: str, max_chars: int) -> list[str]:
    """max_chars を超えたら、なるべく句読点や真ん中あたりで2行に割る"""
    if len(text) <= max_chars:
        return [text]
    mid = len(text) // 2
    best = None
    for m in re.finditer(f"[{re.escape(BREAK_CHARS)}]", text):
        pos = m.end()
        if pos < len(text) and (best is None or abs(pos - mid) < abs(best - mid)):
            best = pos
    cut = best if best and len(text) - best <= max_chars and best <= max_chars else min(max_chars, mid)
    return [text[:cut], text[cut:]]


def clean(text: str) -> str:
    return text.strip().strip(STRIP_CHARS).replace("。", " ").replace("、", " ").strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--model", default=None, help="Whisper モデル（既定は config の transcribe.model）")
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / "config/reels.yaml").read_text())
    sub, tr = cfg["subtitle"], cfg.get("transcribe", {})
    model_name = args.model or tr.get("model", "large-v3-turbo")
    src = Path(args.input)
    name = src.stem

    print(f"🎧 文字起こし中…（モデル: {model_name}）")
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments, info = model.transcribe(
        load_audio(str(src)), language=tr.get("language", "ja"), word_timestamps=True,
        vad_filter=True, initial_prompt=tr.get("initial_prompt"),
    )
    words = []
    for seg in segments:
        for w in seg.words or []:
            words.append({"word": w.word, "start": round(w.start, 3), "end": round(w.end, 3),
                          "prob": round(w.probability, 3)})
    if not words:
        raise SystemExit("⚠️ 音声が見つからなかったよ")

    work = ROOT / "work"; work.mkdir(exist_ok=True)
    (work / f"{name}.words.json").write_text(json.dumps(words, ensure_ascii=False, indent=1))

    caps = build_captions(words, sub["max_chars_per_line"], sub["max_lines"], cfg["cut"]["silence_min_sec"])
    lead = tr.get("lead_sec", 0.05)  # 少し早めに出す（遅れはNG）
    rows = []
    for i, c in enumerate(caps):
        text = clean("".join(w["word"] for w in c))
        if not text:
            continue
        start = max(0.0, c[0]["start"] - lead)
        end = c[-1]["end"] + 0.2
        if i + 1 < len(caps):
            end = min(end, caps[i + 1][0]["start"] - lead)
        rows.append((start, max(end, start + 0.3), wrap(text, sub["max_chars_per_line"])))

    subs = ROOT / "subtitles"; subs.mkdir(exist_ok=True)
    srt = "\n".join(f"{i}\n{fmt_srt(s)} --> {fmt_srt(e)}\n" + "\n".join(lines) + "\n"
                    for i, (s, e, lines) in enumerate(rows, 1))
    (subs / f"{name}.srt").write_text(srt)

    v, a = cfg["video"], sub["animation"]
    sc = a["in_scale"]
    pop = f"\\fscx{sc}\\fscy{sc}\\t(0,{a['in_duration_ms']},\\fscx100\\fscy100)"
    pos = f"\\pos({v['width'] // 2},{sub['position_y']})"
    ass = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {v['width']}", f"PlayResY: {v['height']}",
        "WrapStyle: 2", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding",
        f"Style: Pop,{sub['font']},{sub['font_size']},{hex_to_ass(sub['color'])},{hex_to_ass(sub['color'])},"
        f"{hex_to_ass(sub['outline_color'])},&H80000000,0,0,0,0,100,100,0,0,1,{sub['outline']},{sub['shadow']},"
        f"5,{cfg['safe_zone']['left']},{cfg['safe_zone']['right']},0,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for s, e, lines in rows:
        ass.append(f"Dialogue: 0,{fmt_ass(s)},{fmt_ass(e)},Pop,,0,0,0,,{{{pos}{pop}}}" + "\\N".join(lines))
    (subs / f"{name}.ass").write_text("\n".join(ass) + "\n")

    print(f"✅ {len(words)}語 / テロップ{len(rows)}個")
    print(f"   work/{name}.words.json")
    print(f"   subtitles/{name}.srt")
    print(f"   subtitles/{name}.ass")


if __name__ == "__main__":
    main()
