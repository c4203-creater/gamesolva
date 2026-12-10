"""ソルバー1: 1手先・即時ステータス貪欲型（単ステップ局所最適化）。

見本の greedy.py（score() だけを比較）とは異なり、次の1手（t+1）のみを実行して
- 直後の暫定スコア（round(人数 * GPA) + ボーナス）
- 所持金と状態フラグ（過去問・真面目・挙手）の即時価値
- 即死・危険域（少人数・低GPA・資金欠乏）の回避
を評価して選ぶ。2手先（t+2）の先生条件・連鎖変化・10ステップ目の発表軸は読まない。
"""
import random


def _immediate_value(g) -> float:
    """1手動かした直後の盤面だけを局所評価する。"""
    if g.gameover_reason is not None:
        return -1000.0 + g.score()
    if g.cleared:
        return g.score()

    val = g.score() + g.money * 0.002
    if g.has_kakomon:
        val += 10.0
    if g.is_honest:
        val += 8.0
    if g.raised_hand:
        val += 10.0
    if g.students <= 4:
        val -= 15.0
    if g.gpa < 0.6:
        val -= 25.0
    return val


def act(game):
    """次の1手（t+1）だけで最も局所評価が高い行動を返す。"""
    best_val = float("-inf")
    best_actions = []
    for action in game.legal_actions():
        g = game.clone()
        g.step(action)
        val = _immediate_value(g)
        if val > best_val:
            best_val = val
            best_actions = [action]
        elif val == best_val:
            best_actions.append(action)
    return random.choice(best_actions)
