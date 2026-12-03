"""人間がターミナルで遊ぶ。手は合法手の番号で選ぶ。

uv run python kit/play.py kit/games/sample.py [--seed 0]
"""
import argparse

from arena import load


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    g = load(args.game).Game()
    g.reset(args.seed)
    while not g.done():
        print(g.render())
        legal = g.legal_actions()
        print("  ".join(f"[{i}] {a}" for i, a in enumerate(legal)))
        choice = input("番号> ").strip()
        if choice.isdigit() and int(choice) < len(legal):
            g.step(legal[int(choice)])
    print(g.render())
    print(f"終了。得点 {g.score()}")


if __name__ == "__main__":
    main()
