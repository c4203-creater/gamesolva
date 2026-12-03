"""基準ソルバー: 1手だけ先読みして、直後の得点が最も高い手を選ぶ。同点なら無作為。"""
import random


def act(game):
    best_score, best = float("-inf"), []
    for a in game.legal_actions():
        g = game.clone()
        g.step(a)
        s = g.score()
        if s > best_score:
            best_score, best = s, [a]
        elif s == best_score:
            best.append(a)
    return random.choice(best)
