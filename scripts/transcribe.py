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

import budoux
import numpy as np

import yaml
from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parent.parent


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


SENT_END = "。！？!?"
CLAUSE_END = "、,"


def to_phrases(words):
    """Whisper の細かいトークンを、BudouX で日本語の文節にまとめる（単語の途中で切らないため）
    各文節の時間は、最初の文字のトークンの開始〜最後の文字のトークンの終了"""
    toks = [w for w in words if w["word"].strip()]
    text, owner = "", []
    for i, w in enumerate(toks):
        t = w["word"].strip()
        text += t
        owner += [i] * len(t)
    phrases, pos = [], 0
    for sent in re.findall(r"[^。！？!?]+[。！？!?]*", text):
        for ph in _parser().parse(sent):
            i0, i1 = owner[pos], owner[pos + len(ph) - 1]
            phrases.append({"word": ph, "start": toks[i0]["start"], "end": toks[i1]["end"]})
            pos += len(ph)
    return phrases


_BUDOUX = None


def _parser():
    global _BUDOUX
    if _BUDOUX is None:
        _BUDOUX = budoux.load_default_japanese_parser()
    return _BUDOUX


def disp(t: str) -> str:
    """表示用：。は消す、、は空白に"""
    return t.replace("。", "").replace("、", " ").replace(",", " ")


def build_captions(words, max_chars, max_lines, gap_sec):
    """テロップに分ける。文の終わりで必ず区切り、読点では短くなりすぎない所で区切る"""
    limit = max_chars * max_lines
    caps, cur = [], []

    def length(ws):
        return len(disp("".join(x["word"] for x in ws)).strip())

    def fits(ws):  # 文節の切れ目で max_lines 行以内に収まるか
        return length(ws) <= limit and phrase_wrap([x["word"] for x in ws], max_chars) is not None

    for w in to_phrases(words):
        if cur and (not fits(cur + [w]) or w["start"] - cur[-1]["end"] > gap_sec):
            caps.append(cur); cur = []
        cur.append(w)
        tail = w["word"][-1:]
        if tail in SENT_END or (tail in CLAUSE_END and length(cur) >= max_chars * 0.6):
            caps.append(cur); cur = []
    if cur:
        caps.append(cur)
    return caps


def phrase_wrap(tokens: list[str], max_chars: int):
    """文節の切れ目で2行に割る。両方の行が max_chars 以内で、長さが一番そろう所を選ぶ（読点の後を優先）
    割れない時は None"""
    text = disp("".join(tokens)).strip()
    if len(text) <= max_chars:
        return [text]
    best = None
    for i in range(1, len(tokens)):
        a, b = disp("".join(tokens[:i])).strip(), disp("".join(tokens[i:])).strip()
        if not a or not b or len(a) > max_chars or len(b) > max_chars:
            continue
        score = abs(len(a) - len(b)) - (3 if tokens[i - 1][-1:] in CLAUSE_END else 0)
        if best is None or score < best[0]:
            best = (score, a, b)
    return [best[1], best[2]] if best else None


def wrap_tokens(tokens: list[str], max_chars: int) -> list[str]:
    lines = phrase_wrap(tokens, max_chars)
    if lines:
        return lines
    text = disp("".join(tokens)).strip()
    # 文節で割れない時（1つの文節が長すぎる等）は、文字の種類（ひらがな／カタカナ／漢字など）が変わる所で割る
    cuts = [i for i in range(1, len(text)) if _kind(text[i - 1]) != _kind(text[i])
            and len(text[:i].strip()) <= max_chars and len(text[i:].strip()) <= max_chars]
    i = min(cuts, key=lambda i: abs(len(text) / 2 - i)) if cuts else max_chars
    return [text[:i].strip(), text[i:].strip()]


def _kind(ch: str) -> str:
    if "\u3040" <= ch <= "\u309f":
        return "hira"
    if "\u30a0" <= ch <= "\u30ff":
        return "kata"
    if "\u4e00" <= ch <= "\u9fff":
        return "kanji"
    return "other"


def write_subtitles(words, name: str, cfg: dict) -> int:
    """単語タイミングから .srt と .ass を書く。テロップの数を返す"""
    sub, tr = cfg["subtitle"], cfg.get("transcribe", {})
    caps = build_captions(words, sub["max_chars_per_line"], sub["max_lines"], cfg["cut"]["silence_min_sec"])
    lead = tr.get("lead_sec", 0.05)  # 少し早めに出す（遅れはNG）
    rows = []
    for i, c in enumerate(caps):
        lines = wrap_tokens([w["word"] for w in c], sub["max_chars_per_line"])
        if not "".join(lines).strip():
            continue
        start = max(0.0, c[0]["start"] - lead)
        end = c[-1]["end"] + 0.2
        if i + 1 < len(caps):
            end = min(end, caps[i + 1][0]["start"] - lead)
        rows.append((start, max(end, start + 0.3), lines))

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
    return len(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="動画/音声。--words の時は字幕の名前に使うだけ")
    ap.add_argument("--model", default=None, help="Whisper モデル（既定は config の transcribe.model）")
    ap.add_argument("--words", default=None, help="既存の words.json から字幕だけ作り直す（手で直した後など）")
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / "config/reels.yaml").read_text())
    tr = cfg.get("transcribe", {})
    src = Path(args.input)
    name = src.stem

    if args.words:
        words = json.loads(Path(args.words).read_text())
    else:
        model_name = args.model or tr.get("model", "large-v3-turbo")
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

    n = write_subtitles(words, name, cfg)
    print(f"✅ {len(words)}語 / テロップ{n}個")
    if not args.words:
        print(f"   work/{name}.words.json")
    print(f"   subtitles/{name}.srt")
    print(f"   subtitles/{name}.ass")


if __name__ == "__main__":
    main()
