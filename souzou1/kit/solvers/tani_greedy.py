"""ソルバー1: 直前利得最大化型（1手先・単ステップ貪欲）。

次の1ステップ（t+1）の移動可能レーンのうち、
その1手直後のスコアが最も高くなる手を選ぶ。
2手先の先生条件や状態フラグの長期影響、10ステップ目の発表軸は考慮しない。
"""
import random


def act(game):
    best_score = float("-inf")
    best_actions = []
    for action in game.legal_actions():
        g = game.clone()
        g.step(action)
        s = g.score()
        if s > best_score:
            best_score = s
            best_actions = [action]
        elif s == best_score:
            best_actions.append(action)
    return random.choice(best_actions)
