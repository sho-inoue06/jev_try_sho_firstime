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
