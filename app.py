"""ブラウザで使う判定画面。

使い方（Mac のターミナル）:
  source .venv/bin/activate
  export TYPESAFE_API_KEY=...   # または read -s で入れる
  python3 app.py
→ ブラウザで http://localhost:8000 が開く。止めるときはターミナルで Ctrl+C。

追加のライブラリは要らない（Python 標準の http.server だけで動く）。
自分の Mac の中だけで開く（127.0.0.1）。外からはつながらない。
"""
import json
import os
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from run_jev import HERE, judge, load_rows, save_csv

PORT = int(os.environ.get("PORT", "8000"))
PAGE = HERE / "web" / "index.html"


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/rows":
            rows = [
                {"行ID": r["行ID"], "条": r["保安基準の条"], "行の名前": r["行の名前"],
                 "適用": r["乗用車への適用"], "適用の理由": r["適用の理由"]}
                for r in load_rows()
            ]
            self._json(200, {"行": rows, "キー設定済み": bool(os.environ.get("TYPESAFE_API_KEY"))})
        else:
            self._send(404, "not found", "text/plain; charset=utf-8")

    def do_POST(self):
        if self.path != "/api/judge":
            return self._send(404, "not found", "text/plain; charset=utf-8")
        try:
            n = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(n) or b"{}")
            kaizou = str(body.get("改造内容", "")).strip()
            if not kaizou:
                return self._json(400, {"エラー": "改造内容を入れてください。"})
            result = judge(kaizou)
            result["保存先"] = save_csv(result).name
            self._json(200, result)
        except Exception as e:  # 画面にそのまま理由を出す
            self._json(500, {"エラー": f"{type(e).__name__}: {e}"})

    def log_message(self, fmt, *args):
        pass


def main():
    if not os.environ.get("TYPESAFE_API_KEY"):
        print("注意: TYPESAFE_API_KEY が入っていません。画面は開きますが、判定はできません。")
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://localhost:{PORT}"
    print(f"判定画面を開きました: {url}  （止めるときは Ctrl+C）")
    threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n終了しました。")


if __name__ == "__main__":
    main()
