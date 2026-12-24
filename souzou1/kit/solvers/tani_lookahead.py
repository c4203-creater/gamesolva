"""ソルバー2: 視界2手全探索＋状態評価ヒューリスティック型。

観測できる先2ステップ（最大 3x3 = 9 経路）を全探索し、終端状態について:
- 人数・GPA・お金のバランスとゲームオーバー回避
- 状態フラグ（過去問・授業態度・挙手）の価値
- 残りステップ数に応じた20ステップ目3レーン（左=人数, 中=GPA, 右=資金）への寄せやすさ
を静的評価関数で採点して最良の初手を返す。
"""
from typing import Dict, List, Tuple

TOTAL_STEPS = 20
ACTION_DELTA = {"left": -1, "stay": 0, "right": 1}


def _expected_thesis_potential(
    step_idx: int,
    lane: int,
    students: int,
    gpa: float,
    money: int,
) -> float:
    """残りステップから到達可能な20ステップ目の発表レーンを評価する。"""
    rem = TOTAL_STEPS - step_idx
    best = float("-inf")

    # 左(0): 人数 >= 25 で +80 (未満 -30) + students * 2
    if abs(0 - lane) <= rem:
        if students >= 25:
            left_val = 80.0 + students * 2.0
        else:
            # 残りステップで25に届く見込みを加味した連続評価
            gap = 25 - students
            left_val = -30.0 + students * 2.0 + max(0.0, 55.0 - gap * (4.0 if rem <= 2 else 2.0))
        best = max(best, left_val)

    # 中(1): GPA >= 1.5 で +80 (未満 -30) + round(gpa * 45)
    if abs(1 - lane) <= rem:
        if gpa >= 1.5:
            center_val = 80.0 + gpa * 45.0
        else:
            gap = 1.5 - gpa
            center_val = -30.0 + gpa * 45.0 + max(0.0, 55.0 - gap * (90.0 if rem <= 2 else 45.0))
        best = max(best, center_val)

    # 右(2): お金 >= 12000円で +80 (未満 -30) + money // 200
    if abs(2 - lane) <= rem:
        if money >= 12000:
            right_val = 80.0 + money * 0.005
        else:
            gap = 12000 - money
            right_val = -30.0 + money * 0.005 + max(0.0, 55.0 - gap * (0.009 if rem <= 2 else 0.0045))
        best = max(best, right_val)

    return best


def _evaluate_state(g) -> float:
    """2手先までの終端状態を静的ヒューリスティックで評価する。"""
    if g.gameover_reason is not None:
        return -1000.0 + g.score()
    if g.cleared:
        return g.score()

    rem = TOTAL_STEPS - g.step_idx
    val = g.students * g.gpa + g.bonus_total

    # 20ステップ目の到達可能レーンへの寄せやすさ
    val += _expected_thesis_potential(g.step_idx, g.lane, g.students, g.gpa, g.money)

    # 危険域（即死・破綻リスク）の抑制とバランス評価
    if g.students <= 4:
        val -= (5 - g.students) * 18.0
    if g.gpa < 0.65:
        val -= (0.65 - g.gpa) * 160.0
    if g.money < 4000:
        val -= (4000 - g.money) * 0.008

    # 状態フラグの価値（20ステップ目に近いほど減衰）
    if rem > 1:
        if g.has_kakomon:
            val += 18.0 * (rem / 8.0) + 6.0
        if g.is_honest:
            val += 12.0 * (rem / 8.0) + 4.0
        if g.raised_hand:
            val += 20.0 * (rem / 8.0) + 6.0

    # 中盤までは中央付近が次以降の選択肢を広く保てる
    if rem >= 3 and g.lane == 1:
        val += 4.0

    return val


def act(game):
    # 20ステップ目直前（step == 19）は確定計算で最善レーンを選ぶ
    actions0 = game.legal_actions()
    if game.step_idx == TOTAL_STEPS - 1:
        best_a = actions0[0]
        best_s = float("-inf")
        for a in actions0:
            g1 = game.clone()
            g1.step(a)
            s = g1.score()
            if s > best_s:
                best_s = s
                best_a = a
        return best_a

    # 視界内の先2ステップ（t+1, t+2）のみを探索する
    obs = game.observe()
    has_step2 = len(obs["visible_steps"]) >= 2

    best_val = float("-inf")
    best_action = actions0[0]

    for a0 in actions0:
        g1 = game.clone()
        g1.step(a0)
        if g1.done() or not has_step2:
            val = _evaluate_state(g1)
        else:
            # g1.visible_rows[0] が元の t+2 マス。g1.legal_actions() は t+2 の合法手のみ
            val = float("-inf")
            for a1 in g1.legal_actions():
                g2 = g1.clone()
                g2.step(a1)
                v2 = _evaluate_state(g2)
                if v2 > val:
                    val = v2

        if val > best_val:
            best_val = val
            best_action = a0

    return best_action
