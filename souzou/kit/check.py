"""ゲームが共通 API の約束を守っているか調べる。すべて OK なら終了コード 0。

uv run python kit/check.py kit/games/sample.py
"""
import argparse
import random
import sys
import time

from arena import MAX_STEPS, load

N_SEEDS = 5
MAX_PLAY_SEC = 5.0
MAX_STEP_MS = 1.0  # これより遅いと先読みするソルバーが育たない。NG ではなく注意として出す


def trajectory(game_cls, seed: int, global_seed: int) -> list:
    """決まった方針で最後まで遊び、各手の (合法手, 得点) の列を返す。"""
    random.seed(global_seed)
    g = game_cls()
    g.reset(seed)
    log = []
    while not g.done() and len(log) < MAX_STEPS:
        legal = g.legal_actions()
        log.append((list(legal), g.score()))
        g.step(legal[len(log) % len(legal)])
    log.append(([], g.score()))
    return log


def check(game_cls) -> list[str]:
    errors = []
    for seed in range(N_SEEDS):
        g = game_cls()
        g.reset(seed)
        if g.done() or not g.legal_actions():
            errors.append(f"seed={seed}: reset 直後に終わっている／合法手がない")
            continue

        if trajectory(game_cls, seed, 1) != trajectory(game_cls, seed, 2):
            errors.append(f"seed={seed}: 同じ seed・同じ手順なのに結果が変わる（self.rng 以外の乱数を使っていないか）")

        before = g.render()
        c = g.clone()
        c.step(c.legal_actions()[0])
        if g.render() != before:
            errors.append(f"seed={seed}: clone を動かしたら元のゲームも変わった（deepcopy されない状態がある）")

        rng = random.Random(seed)
        t0 = time.perf_counter()
        steps = 0
        while not g.done():
            legal = g.legal_actions()
            if not legal:
                errors.append(f"seed={seed}: done() が False なのに合法手がない")
                break
            if steps >= MAX_STEPS:
                errors.append(f"seed={seed}: {MAX_STEPS} 手を超えても終わらない")
                break
            g.step(rng.choice(legal))
            steps += 1
        dt = time.perf_counter() - t0
        if dt > MAX_PLAY_SEC:
            errors.append(f"seed={seed}: 無作為プレイ1回に {dt:.1f} 秒かかった（上限 {MAX_PLAY_SEC} 秒）")
        if steps and 1000 * dt / steps > MAX_STEP_MS:
            print(f"注意 seed={seed}: 1手に平均 {1000 * dt / steps:.2f} ms かかった（目安 {MAX_STEP_MS} ms 以内）")
        if not isinstance(g.score(), (int, float)) or g.score() < 0:
            errors.append(f"seed={seed}: score() が0以上の数値でない")
    return errors


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game")
    args = ap.parse_args()
    errors = check(load(args.game).Game)
    for e in errors:
        print("NG", e)
    print("OK" if not errors else f"{len(errors)} 件の問題")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
