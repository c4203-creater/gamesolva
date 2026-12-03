"""ゲームにソルバーを当てて成績を出す。

uv run python kit/arena.py kit/games/sample.py kit/solvers/random_solver.py kit/solvers/greedy.py
"""
import argparse
import csv
import importlib.util
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

DEFAULT_GAMES = 30
TIME_LIMIT_SEC = 0.1
MAX_STEPS = 100_000


def load(path: str):
    p = Path(path).resolve()
    spec = importlib.util.spec_from_file_location(f"{p.parent.name}_{p.stem}", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def play_once(game_cls, act, seed: int, time_limit: float) -> tuple[float, int, int, float]:
    """1ゲーム遊んで (得点, 手数, 違反数, 思考時間の合計) を返す。
    時間超過や不正な手は違反として数え、その手は無作為な合法手に置き換える。"""
    game = game_cls()
    game.reset(seed)
    random.seed(seed)
    steps = violations = 0
    think = 0.0
    while not game.done():
        if steps >= MAX_STEPS:
            raise RuntimeError(f"seed={seed}: {MAX_STEPS} 手を超えても終わらない")
        legal = game.legal_actions()
        view = game.clone()
        t0 = time.perf_counter()
        # 時間超過は事後に検出するだけで打ち切れない。無限ループするソルバーは手で止める
        try:
            a = act(view)
        except Exception as e:
            print(f"  seed={seed} 手{steps}: ソルバーが例外 {e!r}", file=sys.stderr)
            a = None
        dt = time.perf_counter() - t0
        think += dt
        if dt > time_limit or a not in legal:
            violations += 1
            a = random.choice(legal)
        game.step(a)
        steps += 1
    return game.score(), steps, violations, think


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game")
    ap.add_argument("solvers", nargs="+")
    ap.add_argument("-n", type=int, default=DEFAULT_GAMES, help="ゲーム数")
    ap.add_argument("--seed-start", type=int, default=0, help="最初の seed。seed-start から n 個の seed を使う")
    ap.add_argument("--csv", help="seed ごとの結果をこの CSV ファイルに書き出す")
    ap.add_argument("--time-limit", type=float, default=TIME_LIMIT_SEC, help="1手の制限時間[秒]")
    args = ap.parse_args()

    game_cls = load(args.game).Game
    seeds = range(args.seed_start, args.seed_start + args.n)
    rows = []
    print(f"{'solver':<20}{'mean':>10}{'median':>10}{'min':>10}{'max':>10}{'viol':>6}{'ms/step':>8}")
    for path in args.solvers:
        act = load(path).act
        results = [play_once(game_cls, act, s, args.time_limit) for s in seeds]
        rows += [(Path(path).stem, s, *r) for s, r in zip(seeds, results)]
        scores = [r[0] for r in results]
        steps = sum(r[1] for r in results)
        ms = 1000 * sum(r[3] for r in results) / max(steps, 1)
        print(f"{Path(path).stem:<20}{statistics.mean(scores):>10.1f}{statistics.median(scores):>10.1f}"
              f"{min(scores):>10.1f}{max(scores):>10.1f}{sum(r[2] for r in results):>6}{ms:>8.2f}")
    if args.csv:
        with open(args.csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["solver", "seed", "score", "steps", "violations", "think_sec"])
            w.writerows(rows)


if __name__ == "__main__":
    main()
