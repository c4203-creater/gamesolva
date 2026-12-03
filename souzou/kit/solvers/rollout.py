"""基準ソルバー: 各手について、その後を無作為に打つ試行（ロールアウト）を時間の許す限り繰り返し、
平均得点が最も高い手を選ぶ。どのゲームにも clone() だけで使える。"""
import random
import time

TIME_BUDGET_SEC = 0.05
# 1回の試行は最大 ROLLOUT_DEPTH 手で打ち切る。最後にしか得点が出ないゲームでは弱くなる
ROLLOUT_DEPTH = 50


def rollout(game, action, deadline: float) -> float:
    g = game.clone()
    g.step(action)
    for _ in range(ROLLOUT_DEPTH):
        if g.done() or time.perf_counter() > deadline:
            break
        g.step(random.choice(g.legal_actions()))
    return g.score()


def act(game):
    deadline = time.perf_counter() + TIME_BUDGET_SEC
    actions = game.legal_actions()
    totals = [0.0] * len(actions)
    counts = [0] * len(actions)
    i = 0
    while time.perf_counter() < deadline or min(counts) == 0:
        k = i % len(actions)
        totals[k] += rollout(game, actions[k], deadline)
        counts[k] += 1
        i += 1
    best = max(range(len(actions)), key=lambda k: totals[k] / counts[k])
    return actions[best]
