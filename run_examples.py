"""判定デモ②: 3段の例（直接／波及1つ／波及多い）をJevで通し、想定と比べる。

使い方（Mac のターミナル）:
  source .venv/bin/activate
  export TYPESAFE_API_KEY=...   # キーはファイルに書かない
  python3 run_examples.py

data/examples_3dan.json の3例を順に判定し、
  - 例ごとの結果CSV（results/examples_日時_①直接.csv など）
  - まとめ（results/examples_日時_まとめ.csv）… 想定した行の順位と確率、取りこぼし、空振り
を保存する。画面には「ここは微妙」の候補を出す。
"""
import csv
import json
from datetime import datetime

from run_jev import HERE, judge, save_csv

EXAMPLES = HERE / "data" / "examples_3dan.json"
HIGH = 0.5   # これ以上なら「影響あり」と読む
TOP = 10     # 上位何行までを見るか


def score(result, ex):
    judged = [r for r in result["行"] if r["確率"] is not None]
    judged.sort(key=lambda r: -r["確率"])
    rank = {r["行ID"]: i + 1 for i, r in enumerate(judged)}
    prob = {r["行ID"]: r["確率"] for r in judged}
    name = {r["行ID"]: r["行の名前"] for r in result["行"]}
    must, maybe = ex["要確認"], ex["念のため"]
    expected = set(must) | set(maybe)
    misses = [i for i in must if prob.get(i, 0) < HIGH]
    in_top = [i for i in must if rank.get(i, 999) <= TOP]
    false_alarms = [r["行ID"] for r in judged if r["確率"] >= HIGH and r["行ID"] not in expected]
    return {
        "rank": rank, "prob": prob, "name": name,
        "must_in_top": len(in_top), "must_n": len(must),
        "misses": misses, "false_alarms": false_alarms, "judged": judged,
    }


def main():
    data = json.load(open(EXAMPLES, encoding="utf-8"))
    stamp = f"{datetime.now():%Y%m%d_%H%M%S}"
    summary = []
    for ex in data["例"]:
        res = judge(ex["改造内容"])
        save_csv(res, f"examples_{stamp}_{ex['段']}.csv")
        s = score(res, ex)

        print(f"\n■ {ex['段']}：{ex['名前']}（{res['判定行数']}行・{res['時間ms']} ms・${res['料金ドル']:.5f}）")
        print(f"  入力: {ex['改造内容']}")
        print("  上位10行:")
        for r in s["judged"][:TOP]:
            tag = "◎" if r["行ID"] in ex["要確認"] else ("○" if r["行ID"] in ex["念のため"] else "　")
            print(f"   {tag} {r['確率']*100:4.0f}%  {r['行の名前']}")
        print(f"  想定の要確認 {s['must_n']}行のうち上位{TOP}に入った: {s['must_in_top']}行")
        for i in s["misses"]:
            print(f"  ▲取りこぼし: {s['name'].get(i, i)}  {s['prob'].get(i, 0)*100:.0f}%（{s['rank'].get(i, '-')}位）")
        for i in s["false_alarms"]:
            print(f"  ▲空振り（想定外で{HIGH*100:.0f}%以上）: {s['name'].get(i, i)}  {s['prob'][i]*100:.0f}%")

        for kind, ids in (("要確認", ex["要確認"]), ("念のため", ex["念のため"])):
            for i in ids:
                summary.append([ex["段"], kind, i, s["name"].get(i, i),
                                f"{s['prob'].get(i, 0):.2f}", s["rank"].get(i, "")])
        for i in s["false_alarms"]:
            summary.append([ex["段"], "想定外", i, s["name"][i], f"{s['prob'][i]:.2f}", s["rank"][i]])

    path = HERE / "results" / f"examples_{stamp}_まとめ.csv"
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["段", "想定", "行ID", "行の名前", "Jevの確率", "順位"])
        w.writerows(summary)
    print(f"\nまとめを保存しました: results/{path.name}")
    print("▲の行が「ここは微妙」の候補です。")


if __name__ == "__main__":
    main()
