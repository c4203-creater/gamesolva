"""『爆増！単位＆学生軍団ランナー』ドット風Webゲームサーバー（Python標準ライブラリのみ）。

使い方:
    uv run python kit/play_tani_web.py [--port 8000] [--no-browser]
"""
import argparse
import json
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict

KIT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(KIT_DIR))

from games.tani_runner import Game  # noqa: E402
from solvers import tani_greedy, tani_lookahead, tani_montecarlo  # noqa: E402

HTML_PATH = KIT_DIR / "web" / "tani_runner.html"
SOLVERS = {
    "greedy": tani_greedy.act,
    "lookahead": tani_lookahead.act,
    "montecarlo": tani_montecarlo.act,
}


class GameSessionStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._games: Dict[str, Game] = {}

    def _get_or_create(self, session_id: str) -> Game:
        if session_id not in self._games:
            g = Game()
            g.reset(0)
            self._games[session_id] = g
        return self._games[session_id]

    def reset(self, session_id: str, seed: int) -> dict:
        with self._lock:
            g = Game()
            g.reset(seed)
            self._games[session_id] = g
            return self._payload(g, seed)

    def step(self, session_id: str, action: str) -> dict:
        with self._lock:
            g = self._get_or_create(session_id)
            if not g.done() and action in g.legal_actions():
                g.step(action)
            return self._payload(g)

    def hint(self, session_id: str, solver_key: str) -> dict:
        with self._lock:
            g = self._get_or_create(session_id)
            if g.done():
                return {"action": None}
            fn = SOLVERS.get(solver_key, tani_montecarlo.act)
            act_choice = fn(g.clone())
            return {"action": act_choice, "solver": solver_key}

    @staticmethod
    def _payload(g: Game, seed: int = None) -> dict:
        obs = g.observe()
        obs["legal_actions"] = g.legal_actions()
        obs["history"] = list(g.history)
        if seed is not None:
            obs["seed"] = seed
        return obs


STORE = GameSessionStore()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        return

    def _send_json(self, data: dict, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            html = HTML_PATH.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        try:
            data = self._read_json()
        except Exception:
            self._send_json({"error": "invalid json"}, HTTPStatus.BAD_REQUEST)
            return

        session_id = str(data.get("session_id", "default"))

        if self.path == "/api/reset":
            try:
                seed = int(data.get("seed", 0))
            except (TypeError, ValueError):
                seed = abs(hash(str(data.get("seed", "0")))) % 1_000_000
            self._send_json(STORE.reset(session_id, seed))
            return

        if self.path == "/api/step":
            action = str(data.get("action", ""))
            self._send_json(STORE.step(session_id, action))
            return

        if self.path == "/api/hint":
            solver_key = str(data.get("solver", "montecarlo"))
            self._send_json(STORE.hint(session_id, solver_key))
            return

        self.send_error(HTTPStatus.NOT_FOUND)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    url = f"http://{args.host}:{args.port}/"
    print(f"ドット風Webゲームを起動しました: {url}")
    print("終了するには Ctrl+C を押してください。")
    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nサーバーを終了しました。")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
