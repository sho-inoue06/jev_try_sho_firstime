"""改造内容を入れると、保安基準の各行に影響する確率をJevで出す。

使い方（Mac のターミナル）:
  export TYPESAFE_API_KEY=...   # キーはこのターミナルの中だけで設定する
  python3 run_jev.py "車高調に交換して車高を40mm下げる"

data/rows_jouyou_*.csv（第2〜12条、第32〜42条の灯火器）をまとめて読む。
「乗用車への適用」が ○ の行だけJevに聞き、— の行は判定せずに表示する。
結果は results/result_YYYYMMDD_HHMMSS.csv に保存する。
画面で使うときは app.py を起動する。
"""
import csv
import sys
import time
from datetime import datetime
from pathlib import Path

from typesafe_sdk import TypeSafeClient

HERE = Path(__file__).resolve().parent
ROW_FILES = sorted((HERE / "data").glob("rows_jouyou_*.csv"))
MODEL = "jev-1.16.0"
VEHICLE = "普通乗用車（乗車定員10人未満、四輪、車両総重量3.5t以下）"


def load_rows():
    rows = []
    for path in ROW_FILES:
        with open(path, encoding="utf-8-sig") as f:
            rows += list(csv.DictReader(f))
    return rows


def judge(kaizou, vehicle=VEHICLE):
    """改造内容を判定して、行ごとの結果と使用量を返す（画面版 app.py からも使う）。"""
    rows = load_rows()
    targets = [r for r in rows if r["乗用車への適用"] == "○"]
    questions = {
        r["行の名前"]: {
            "type": "noul",
            "instructions": (
                f"【保安基準の行】{r['行の名前']}（{r['根拠']}） "
                f"【この行が定めていること】{r['Jevに渡す中身（要旨）']} "
                "【質問】入力された改造内容は、この行の基準への適合確認に影響しますか？（見直し・確認が必要になるか）"
            ),
        }
        for r in targets
    }
    state = {"改造内容": kaizou, "車両": vehicle}

    t0 = time.perf_counter()
    with TypeSafeClient() as client:
        res = client.system_one(state=state, questions=questions, model=MODEL)
    wall_ms = (time.perf_counter() - t0) * 1000

    nouls = res.nouls
    out = []
    for r in rows:
        name = r["行の名前"]
        p = nouls[name].noul if name in nouls else None
        out.append({
            "行ID": r["行ID"],
            "条": r["保安基準の条"],
            "行の名前": name,
            "根拠": r["根拠"],
            "適用": r["乗用車への適用"],
            "確率": p,
            "適用の理由": r["適用の理由"],
        })
    tin = res.usage.input_tokens or 0
    return {
        "改造内容": kaizou,
        "車両": vehicle,
        "行": out,
        "判定行数": len(targets),
        "全行数": len(rows),
        "入力トークン": tin,
        "料金ドル": tin * 0.042 / 1_000_000,
        "時間ms": round(wall_ms),
    }


def save_csv(result, name=None):
    (HERE / "results").mkdir(exist_ok=True)
    path = HERE / "results" / (name or f"result_{datetime.now():%Y%m%d_%H%M%S}.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["改造内容", result["改造内容"]])
        w.writerow(["行ID", "保安基準の条", "行の名前", "乗用車への適用", "影響ありの確率", "適用の理由"])
        for r in result["行"]:
            p = r["確率"]
            w.writerow([r["行ID"], r["条"], r["行の名前"], r["適用"], "" if p is None else f"{p:.2f}", r["適用の理由"]])
    return path


def main():
    if len(sys.argv) < 2:
        print('使い方: python3 run_jev.py "改造内容"')
        sys.exit(1)
    result = judge(sys.argv[1])

    print(f"\n改造内容: {result['改造内容']}\n")
    for r in sorted(result["行"], key=lambda x: -(x["確率"] if x["確率"] is not None else -1)):
        p = r["確率"]
        if p is None:
            print(f"   —   {r['行の名前']}（適用外: {r['適用の理由']}）")
        else:
            bar = "█" * round(p * 20)
            print(f"{p*100:5.0f}%  {bar:<20}  {r['行の名前']}")

    print(f"\n判定した行: {result['判定行数']}行 / 全{result['全行数']}行")
    print(f"入力トークン: {result['入力トークン']}  料金の目安: ${result['料金ドル']:.6f}")
    print(f"かかった時間（通信込み）: {result['時間ms']} ms")
    path = save_csv(result)
    print(f"結果を保存しました: {path.name}")


if __name__ == "__main__":
    main()
