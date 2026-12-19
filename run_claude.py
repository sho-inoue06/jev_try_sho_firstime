"""Jevと同じ行・同じ質問を Claude に聞いて、確率（0〜100）と理由を出し、Jevと並べる。

使い方（Mac のターミナル）:
  pip install anthropic
  ant auth login                # または export ANTHROPIC_API_KEY=...（キーはファイルに書かない）
  python3 run_claude.py "車高調に交換して車高を40mm下げる。18インチのアルミホイールと扁平タイヤに交換する。"

オプション:
  --runs 3                      同じ質問を何回聞くか（ばらつきを見る。既定3回）
  --model claude-opus-5-5       使うモデル（claude-sonnet-5-5 / claude-haiku-5-5 も可）
  --jev results/result_....csv  run_jev.py の結果CSV。指定すると Jev の確率を横に並べる
  --no-reason                   理由を書かせない（速さ・料金を Jev に近い条件で比べる）
  --cli                         API ではなく、Mac でサインイン済みの Claude Code（claude -p）を使う。
                                料金は Console ではなく Claude のサブスク（Pro/Max 等）の利用枠から引かれる
  --full                        要旨に加えて、細目告示第2節（第84〜93条）と別添2・6・9・124・125の
                                全文（data/fulltext/）も渡す。協定規則の本文は長すぎるので要旨のまま

結果は results/claude_YYYYMMDD_HHMMSS.csv に保存する（行ごとに各回の確率・平均・幅・理由）。
"""
import argparse
import csv
import json
import statistics
import subprocess
import time
from datetime import datetime

try:
    import anthropic
except ImportError:  # --cli だけ使うなら anthropic は要らない
    anthropic = None

from run_jev import HERE, VEHICLE, load_rows

# 1Mトークンあたりのドル（入力, 出力）。2026-11 時点の公開価格
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


FULLTEXT = HERE / "data" / "fulltext"
DOC_NAMES = {
    "S084": "細目告示 第84条", "S085": "細目告示 第85条", "S085-2": "細目告示 第85条の2",
    "S085-3": "細目告示 第85条の3", "S086": "細目告示 第86条", "S087": "細目告示 第87条",
    "S088": "細目告示 第88条", "S089": "細目告示 第89条", "S090": "細目告示 第90条",
    "S091": "細目告示 第91条", "S092": "細目告示 第92条", "S093": "細目告示 第93条",
    "B002": "細目告示 別添2", "B006": "細目告示 別添6", "B009": "細目告示 別添9",
    "B124": "細目告示 別添124", "B125": "細目告示 別添125",
}


def fulltext_block():
    """条文の全文をまとめた資料（毎回同じ中身なのでキャッシュして2回目以降を安くする）。"""
    parts = [
        f"<資料 名前=\"{name}\">\n{(FULLTEXT / f'{key}.txt').read_text(encoding='utf-8')}\n</資料>"
        for key, name in DOC_NAMES.items()
    ]
    text = (
        "以下は国土交通省「道路運送車両の保安基準の細目を定める告示」の該当部分の全文です。"
        "各行の根拠に当たる資料を読んで判断してください。\n\n" + "\n\n".join(parts)
    )
    return {"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}


def build_prompt(kaizou, targets, with_reason):
    lines = "\n".join(
        f"- 【保安基準の行】{r['行の名前']}（{r['根拠']}） 【この行が定めていること】{r['Jevに渡す中身（要旨）']}"
        for r in targets
    )
    ask = "「影響あり」の確率を0〜100の整数で答えてください。"
    if with_reason:
        ask += "理由は40字以内で書いてください。"
    return (
        "あなたは自動車の改造と保安基準の適用整理の担当者です。\n"
        f"【車両】{VEHICLE}\n【改造内容】{kaizou}\n\n"
        f"次の{len(targets)}行それぞれについて、【質問】入力された改造内容は、この行の基準への適合確認に"
        f"影響しますか？（見直し・確認が必要になるか）に{ask}\n"
        "全部の行に1回ずつ答え、行の名前は【保安基準の行】の文字列をそのまま使うこと。\n\n"
        f"{lines}"
    )


def build_schema(names, with_reason):
    item = {"行": {"type": "string", "enum": names}, "p": {"type": "integer"}}
    if with_reason:
        item["理由"] = {"type": "string"}
    return {
        "type": "object",
        "properties": {
            "結果": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": item,
                    "required": list(item),
                    "additionalProperties": False,
                },
            }
        },
        "required": ["結果"],
        "additionalProperties": False,
    }


CLI_MODEL = {"claude-opus-5-5": "opus", "claude-sonnet-5-5": "sonnet", "claude-haiku-5-5": "haiku"}


def ask_once_cli(model, prompt, schema, full):
    """claude -p（サブスクの枠）で聞く。ツールは使わせず、決めた形のJSONだけ返させる。"""
    text = (fulltext_block()["text"] + "\n\n" if full else "") + prompt
    t0 = time.perf_counter()
    cp = subprocess.run(
        ["claude", "-p", "--model", CLI_MODEL.get(model, model), "--output-format", "json",
         "--tools", "", "--no-session-persistence", "--json-schema", json.dumps(schema, ensure_ascii=False)],
        input=text, capture_output=True, text=True, timeout=900,
    )
    ms = (time.perf_counter() - t0) * 1000
    meta = json.loads(cp.stdout)
    if meta.get("is_error"):
        raise RuntimeError(f"claude -p が失敗しました: {meta.get('result')}")
    data = meta.get("structured_output")
    if data is None:
        raw = meta.get("result", "")
        data = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
    ans = {a["行"]: a for a in data["結果"]}
    u = meta.get("usage") or {}
    tin = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    # サブスクの枠なので実際の請求はない。total_cost_usd はAPIで払った場合の目安
    return ans, ms, tin, u.get("output_tokens") or 0, meta.get("total_cost_usd") or 0


def ask_once(client, model, prompt, schema, full):
    kwargs = {}
    if model in ("claude-opus-5-5", "claude-sonnet-5-5"):
        # 安全側の判定で断られたときは、サーバー側で別モデルに回す
        kwargs = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    t0 = time.perf_counter()
    res = client.beta.messages.create(
        model=model,
        max_tokens=16000,
        thinking={"type": "adaptive"},
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content": ([fulltext_block()] if full else []) + [{"type": "text", "text": prompt}]}],
        **kwargs,
    )
    ms = (time.perf_counter() - t0) * 1000
    if res.stop_reason == "refusal":
        raise RuntimeError("Claude が回答を断りました")
    text = next(b.text for b in res.content if b.type == "text")
    ans = {a["行"]: a for a in json.loads(text)["結果"]}
    pin, pout = PRICES.get(model, (0, 0))
    u = res.usage
    cw = u.cache_creation_input_tokens or 0
    cr = u.cache_read_input_tokens or 0
    # キャッシュ書き込みは入力の1.25倍、読み出しは0.1倍
    cost = (u.input_tokens * pin + cw * pin * 1.25 + cr * pin * 0.1 + u.output_tokens * pout) / 1_000_000
    return ans, ms, u.input_tokens + cw + cr, u.output_tokens, cost


def load_jev(path):
    if not path:
        return {}
    out = {}
    with open(path, encoding="utf-8-sig") as f:
        for row in list(csv.reader(f))[2:]:
            if len(row) >= 4 and row[3]:
                out[row[1]] = round(float(row[3]) * 100)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kaizou")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--jev")
    ap.add_argument("--no-reason", action="store_true")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--cli", action="store_true")
    a = ap.parse_args()
    with_reason = not a.no_reason

    targets = [r for r in load_rows() if r["乗用車への適用"] == "○"]
    names = [r["行の名前"] for r in targets]
    prompt = build_prompt(a.kaizou, targets, with_reason)
    schema = build_schema(names, with_reason)
    jev = load_jev(a.jev)

    client = None if a.cli else anthropic.Anthropic()
    runs = []
    for i in range(a.runs):
        if a.cli:
            ans, ms, tin, tout, cost = ask_once_cli(a.model, prompt, schema, a.full)
        else:
            ans, ms, tin, tout, cost = ask_once(client, a.model, prompt, schema, a.full)
        runs.append(ans)
        note = "（サブスク枠。APIなら約）" if a.cli else "約"
        print(f"{i+1}回目: {ms/1000:.1f}秒  入力{tin}・出力{tout}トークン  {note}${cost:.4f}")

    table = []
    for n in names:
        ps = [r[n]["p"] for r in runs if n in r]
        reason = next((r[n].get("理由", "") for r in runs if n in r), "")
        table.append((n, ps, statistics.mean(ps) if ps else None, reason))
    table.sort(key=lambda x: -(x[2] or -1))

    print(f"\n改造内容: {a.kaizou}（{a.model}、{'全文' if a.full else '要旨'}、{a.runs}回の平均）\n")
    print("  平均  幅     Jev   行")
    for n, ps, m, reason in table:
        width = max(ps) - min(ps) if ps else 0
        j = f"{jev[n]:3d}%" if n in jev else "  - "
        print(f"{m:5.0f}%  ±{width/2:<4.0f} {j}  {n}" + (f"  … {reason}" if reason else ""))

    if jev:
        top = lambda d: set(sorted(d, key=lambda k: -d[k])[:10])
        mine = {n: m for n, _, m, _ in table}
        print(f"\n上位10行の一致: {len(top(mine) & top(jev))}/10")

    (HERE / "results").mkdir(exist_ok=True)
    path = HERE / "results" / f"claude_{datetime.now():%Y%m%d_%H%M%S}.csv"
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["改造内容", a.kaizou, "モデル", a.model, "渡したもの", "全文" if a.full else "要旨"])
        w.writerow(["行の名前"] + [f"{i+1}回目" for i in range(a.runs)] + ["平均", "Jev", "理由（1回目）"])
        for n, ps, m, reason in table:
            w.writerow([n] + ps + [f"{m:.0f}", jev.get(n, ""), reason])
    print(f"結果を保存しました: {path.name}")


if __name__ == "__main__":
    main()
