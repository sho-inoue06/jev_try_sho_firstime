# jev_try_sho_firstime

改造内容を入れると、道路運送車両の保安基準の各行（条・細目告示第2節・別添・協定規則）に
「影響しそうな確率」を出す試作です。判定には TypeSafe AI の Jev（noul 型の質問）を使います。

- 適合判断ではなく、適用整理の漏れ防止（確認が要りそうな行の候補出し）が目的です。
- 公開情報（国土交通省「道路運送車両の保安基準（2026年3月31日現在）」）とダミーの改造内容だけを使います。社内データは入れません。

## 行の切り方

- 改造の確認は細目告示**第2節**を見る。
- 1つの条につき「第2節の条」で1行、別添ごとに1行、協定規則ごとに1行。
- 車種に適用されない行は判定せず「—」とする。
- いまは乗用車（専ら乗用・乗車定員10人未満・四輪・車両総重量3.5t以下）、第2条〜第12条だけ（43行、うち適用35行）。

## ファイル

| パス | 中身 |
| --- | --- |
| `data/rows_jouyou_02-12.csv` | 行リスト（行ID／条／行の名前／根拠／乗用車への適用／適用の理由／Jevに渡す中身） |
| `data/questions_jouyou_02-12.json` | 適用○の行を Playground にそのまま貼れる形にしたもの |
| `scripts/make_rows.py` | 行リストと questions JSON を作り直すスクリプト |
| `run_jev.py` | 改造内容を渡すと全行を判定し、確率順に表示して `results/` にCSVで保存する |
| `app.py` ＋ `web/index.html` | ブラウザで使う判定画面（入力欄・例・確率バーの表・並べ替え） |
| `run_claude.py` | 同じ行・同じ質問を Claude に聞き、確率と理由を出して Jev と並べる（比較用） |
| `data/fulltext/` | 細目告示第2節 第84〜93条と別添2・6・9・124・125の全文（国交省PDFから文字だけ抜き出したもの）。`run_claude.py --full` で使う |

## 使い方

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install typesafe-sdk
export TYPESAFE_API_KEY=...   # キーはファイルに書かず、ターミナルで設定する
python3 run_jev.py "車高調に交換して車高を40mm下げる。18インチのアルミホイールと扁平タイヤに交換する。"
```

### 画面で使う

```sh
source .venv/bin/activate
read -s "TYPESAFE_API_KEY?キーを貼ってEnter: "; export TYPESAFE_API_KEY
python3 app.py
```

ブラウザで http://localhost:8000 が開きます。改造内容を入れて「判定する」（⌘+Enter でも可）。
止めるときはターミナルで Ctrl+C。自分の Mac の中だけで開き、外からはつながりません。

Python 3.10 以上が必要です。料金は入力100万トークンあたり $0.042（35行で約2,000トークン＝$0.0001未満）。

## Claude と比べる（run_claude.py）

```sh
pip install anthropic
ant auth login                # または export ANTHROPIC_API_KEY=...（キーはファイルに書かない）
python3 run_claude.py "車高調に交換して車高を40mm下げる。18インチのアルミホイールと扁平タイヤに交換する。" \
  --runs 3 --jev results/result_20261219_124827.csv          # 要旨だけ渡す（Jevと同じ条件）
python3 run_claude.py "（同じ改造内容）" --runs 3 --full --jev results/result_20261219_124827.csv   # 条文の全文も渡す
```

- 3回聞いて、行ごとの平均と幅（ばらつき）、1回目の理由、Jevの確率を並べて `results/claude_*.csv` に保存します。
- 既定のモデルは `claude-opus-5-5`。`--model claude-sonnet-5-5` や `--model claude-haiku-5-5` で安いモデルも試せます。
- Claude API の料金は claude.ai のサブスクとは別に、Claude Console の残高から引かれます。
- `--cli` を付けると、API ではなく Mac でサインイン済みの Claude Code（`claude -p`）で聞きます。こちらはサブスク（Pro/Max 等）の利用枠から引かれ、APIキーは要りません（`pip install anthropic` も不要）。1回ごとに Claude Code の起動時間が数秒かかります。

```sh
python3 run_claude.py "（改造内容）" --cli --runs 3 --full --jev results/result_20261219_124827.csv
```
- `--full` の全文は毎回同じなのでキャッシュされ、2回目以降の入力料金は約1/10になります。協定規則の本文は長すぎるので要旨のままです。
