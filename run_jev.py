"""改造内容を入れると、保安基準の各行に影響する確率をJevで出す。

使い方（Mac のターミナル）:
  export TYPESAFE_API_KEY=...   # キーはこのターミナルの中だけで設定する
  python3 run_jev.py "車高調に交換して車高を40mm下げる"

同じフォルダの rows_jouyou_02-12.csv を読む。
「乗用車への適用」が ○ の行だけJevに聞き、— の行は判定せずに表示する。
結果は result_YYYYMMDD_HHMMSS.csv に保存する。
"""
import csv
import sys
import time
from datetime import datetime
from pathlib import Path

from typesafe_sdk import TypeSafeClient

HERE = Path(__file__).resolve().parent
ROWS = HERE / "data" / "rows_jouyou_02-12.csv"
MODEL = "jev-1.16.0"
VEHICLE = "普通乗用車（乗車定員10人未満、四輪、車両総重量3.5t以下）"


def main():
    if len(sys.argv) < 2:
        print('使い方: python3 run_jev.py "改造内容"')
        sys.exit(1)
    kaizou = sys.argv[1]
    rows = list(csv.DictReader(open(ROWS, encoding="utf-8-sig")))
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
    state = {"改造内容": kaizou, "車両": VEHICLE}

    t0 = time.perf_counter()
    with TypeSafeClient() as client:
        res = client.system_one(state=state, questions=questions, model=MODEL)
    wall_ms = (time.perf_counter() - t0) * 1000

    nouls = res.nouls
    out = []
    for r in rows:
        name = r["行の名前"]
        p = nouls[name].noul if name in nouls else None
        out.append((r["保安基準の条"], name, r["乗用車への適用"], p, r["適用の理由"]))

    print(f"\n改造内容: {kaizou}\n")
    for jou, name, tekiyou, p, riyuu in sorted(out, key=lambda x: -(x[3] if x[3] is not None else -1)):
        if p is None:
            print(f"   —   {name}（適用外: {riyuu}）")
        else:
            bar = "█" * round(p * 20)
            print(f"{p*100:5.0f}%  {bar:<20}  {name}")

    tin = res.usage.input_tokens or 0
    print(f"\n判定した行: {len(targets)}行 / 全{len(rows)}行")
    print(f"入力トークン: {tin}  料金の目安: ${tin * 0.042 / 1_000_000:.6f}")
    print(f"かかった時間（通信込み）: {wall_ms:.0f} ms")

    (HERE / "results").mkdir(exist_ok=True)
    path = HERE / "results" / f"result_{datetime.now():%Y%m%d_%H%M%S}.csv"
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["改造内容", kaizou])
        w.writerow(["保安基準の条", "行の名前", "乗用車への適用", "影響ありの確率", "適用の理由"])
        for jou, name, tekiyou, p, riyuu in out:
            w.writerow([jou, name, tekiyou, "" if p is None else f"{p:.2f}", riyuu])
    print(f"結果を保存しました: {path.name}")


if __name__ == "__main__":
    main()
