"""『爆増！単位＆学生軍団ランナー』熊本大学・黒髪キャンパス風ドット絵Webサーバー（Python標準ライブラリのみ）。

使い方:
    uv run python kit/play_tani_campus.py [--port 8002] [--no-browser]
"""
import argparse
import json
import mimetypes
import re
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, Optional

KIT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(KIT_DIR))

from games.tani_runner import Game  # noqa: E402

HTML_PATH = KIT_DIR / "web" / "tani_runner_campus.html"
PARENT_IMAGES_DIR = KIT_DIR / "web" / "static" / "images" / "parents"


class SessionStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._games: Dict[str, Game] = {}

    def _get(self, session_id: str) -> Game:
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
            g = self._get(session_id)
            if not g.done() and action in g.legal_actions():
                g.step(action)
            return self._payload(g)

    @staticmethod
    def _payload(g: Game, seed: Optional[int] = None) -> dict:
        obs = g.observe()
        obs["legal_actions"] = g.legal_actions()
        obs["history"] = list(g.history)
        if seed is not None:
            obs["seed"] = seed
        return obs


STORE = SessionStore()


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
        prefix = "/static/images/parents/"
        if self.path.startswith(prefix):
            filename = self.path[len(prefix):].split("?", 1)[0]
            if not re.fullmatch(r"parent_[a-z0-9_]+\.png", filename):
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            image_path = PARENT_IMAGES_DIR / filename
            try:
                image = image_path.read_bytes()
            except OSError:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", mimetypes.guess_type(filename)[0] or "image/png")
            self.send_header("Content-Length", str(len(image)))
            self.end_headers()
            self.wfile.write(image)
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

        self.send_error(HTTPStatus.NOT_FOUND)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8002)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    url = f"http://{args.host}:{args.port}/"
    print(f"黒髪キャンパス風ドット絵画面を起動しました: {url}")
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
