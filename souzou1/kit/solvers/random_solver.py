"""基準ソルバー: 合法手から無作為に選ぶ。"""
import random


def act(game):
    return random.choice(game.legal_actions())
