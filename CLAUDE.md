# CLAUDE.md

<!-- りょっぴーがここに編集ルールを定義していく用。下は叩き台。 -->

## プロジェクト概要
撮影した動画を Instagram リール用（9:16 縦型）に編集するプロジェクト。
カット編集・エフェクト・字幕（テロップ）を加えて `output/` に書き出す。

## ディレクトリ
- `input/` 元素材（編集しない・上書き禁止）
- `work/` 中間ファイル
- `output/` 完成品
- `subtitles/` 字幕ファイル（.srt / .ass）
- `assets/` フォント・BGM・効果音・オーバーレイ
- `config/reels.yaml` 書き出し仕様
- `scripts/` 編集用スクリプト
- `templates/figures/` 図解テンプレート（HTML）
- `figures/` 動画ごとの図解データ（JSON）

## ルール
- 書き出しは `config/reels.yaml` の仕様に従う
- 字幕は `safe_zone` の内側に配置する
- `input/` のファイルは絶対に変更・削除しない

## 字幕スタイル（ポップ系・強調色あり）
数値は `config/reels.yaml` の `subtitle` が正。変える時は両方そろえる。

- フォント: Noto Sans CJK JP Black（`assets/fonts/NotoSansCJKjp-Black.otf`、Noto Sans JP と同じデザイン、OFLライセンス）
  - ASS の Fontname は `Noto Sans CJK JP Black`
  - 焼き込みは `ass=字幕.ass:fontsdir=assets/fonts` でフォントを読ませる
- サイズ: 80px 前後（1080px幅基準）。1行は最大14文字くらい、最大2行まで
- 色:
  - 基本: 白 `#FFFFFF`
  - 強調（キーワード・数字・オチ）: 黄 `#FFE600`
  - 強調2（感情・ツッコミ）: ピンク `#FF4FA3`
  - 強調色は1テロップにつき1〜2語まで。使いすぎると強調にならない
- フチ: 黒 `#000000` 8px ＋ 軽い影
- 形式: 字幕は `.ass` で作る（色・アニメーションを指定できるため）。`.srt` はそのままでは使わない
  - 注意: ASS の色は BGR 順。黄 `#FFE600` → `&H00E6FF&`、ピンク `#FF4FA3` → `&HA34FFF&`
- 位置: 画面の中央より少し下（上から約62%の位置、y≒1190px）。`safe_zone` の外には出さない

## 字幕アニメーション
- ポップイン: 出るときに 120% → 100% に約150msで縮める
  - ASS の例: `{\fscx120\fscy120\t(0,150,\fscx100\fscy100)}`
- 消えるときはアニメなし（パッと消す）
- 表示タイミングは音声に合わせる。早く出すのはOK、遅れて出すのはNG

## カット方針（テンポ速め）
- 0.3秒以上の無音はカットする
- 切った部分の前後には0.1秒ずつ余白を残す（言葉の頭や語尾が切れないように）
- 「えー」「あのー」「えっと」などのフィラーは削る
- 冒頭2〜3秒で一番おもしろい所か結論を見せる（前置きから始めない）
- カットしたら必ず見返して、言葉が不自然に途切れていないか確認する
- 自動カット: `python3 scripts/cut_silence.py 動画` → `work/<名前>_cut.mp4` と字幕 `subtitles/<名前>_cut.ass`
  - 文字起こしの単語タイミングでしゃべっている所を残す → 実際の音量で端を補正（Whisper のタイミングは0.1〜0.5秒ズレるため）
  - 残した区間は `work/<名前>.cuts.json`。`--dry-run` で区間だけ確認できる
  - 無音の基準（`cut.silence_db: auto`）は動画ごとに雑音レベルから自動で決める。うまくいかない時は数字で固定する
  - 字幕は元の文字起こし（句読点あり）をカット後の時間にずらして作る。カット後の動画を文字起こしし直すと句読点が消えるのでやらない
  - Whisper が文字にしなかった声（「まあ、なんだろう」など）はカットされる。大事な発言が消えていないか見返す
  - Whisper はフィラーを文字にしないことがある。その時はフィラーが残るので見返して手で切る
- 作業の順番: リール仕様に変換 → 無音カット（字幕も自動）→ 字幕の見直し → 図解 → 字幕の焼き込み

## 図解（字幕と組み合わせる）
- 字幕だけだと伝わりにくい所（手順・比較・数字）に図解を出す
- 図解は字幕の上の「図解エリア」に置く: 960x760、中心 y=700（上端 y=320／下端 y=1080）。字幕（y≒1190）とは重ねない
- テンプレートは3種類（`templates/figures/`）
  - `steps` 手順（3ステップまで）: `{ "template":"steps", "title":"...", "items":["...","..."] }`
  - `compare` 比較（右側をおすすめ側にする）: `{ "template":"compare", "title":"...", "left":{"label":"...","points":[]}, "right":{...} }`
  - `number` 数字を強調: `{ "template":"number", "title":"...", "value":"6", "unit":"時間", "note":"..." }`
- 図解の文字も字幕と同じフォント・色ルール。強調は `<em>`（黄マーカー）か `<span class='pink'>`
- 1つの図解は2〜4秒表示。字幕で同じ内容を読み上げているタイミングに合わせる
- 作り方:
  1. `figures/xxx.json` を書く
  2. `node scripts/render_figure.js figures/xxx.json` → `work/xxx.png`
  3. `scripts/overlay_figure.sh 入力.mp4 work/xxx.png 開始秒 終了秒` で重ねる（ポップイン付き）
- 図解は字幕より前に重ねる（重ね順: 映像 → 図解 → 字幕）

## 文字起こし（faster-whisper）
- `python3 scripts/transcribe.py 動画` で、単語タイミング・.srt・.ass を自動で作る
  - `work/<名前>.words.json`: 単語ごとの開始/終了秒（無音・フィラーカットに使う）
  - `subtitles/<名前>.ass`: このファイルのスタイル＋ポップイン入りの字幕
- モデルは `large-v3-turbo`（CPU・int8）。設定は `config/reels.yaml` の `transcribe`
- 固有名詞が多い時は `transcribe.initial_prompt` に書く
- テロップの区切りと改行は BudouX（日本語の文節区切り）で決める。単語の途中では切らない
  - BudouX も読み違えることがある（例：「最近は｜まっている」）。見直しで直す
- 自動の字幕は必ず見直す。誤字を直して、強調色（`{\c&H00E6FF&}語{\c}`）は手で入れる
  - words.json を直した時は `python3 scripts/transcribe.py 名前.mp4 --words work/名前.words.json` で字幕だけ作り直せる
- このクラウド環境は「reels-editor」環境（Hugging Face への通信を許可済み）。Default 環境だとモデルを落とせない

## 使用プラグイン
- Local Whisper：アカウントに入れたけど、クラウドのセッションからは未確認。文字起こしは上の faster-whisper を使う

## Claude の返し方
- 作業中は約1分ごとに進捗を「進捗: XX%」で出す
- チャットの返しは本質だけまとめる。注釈は短く、1文は端的に
