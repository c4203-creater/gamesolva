"""ソルバー3: UCB1適応配分＋方策付きモンテカルロ期待値探索型。

ゲームの非公開な内部重み（出現確率やルートバイアス）を複製せず、
本物の game.clone() と game.step() を使って Step 10 までの未確定展開をシミュレートし、
最終到達スコアの期待値を直接推定して最善手を選ぶ。
- 探索配分: UCB1 により有望な枝へシミュレーション回数を集中させる。
- ロールアウト方策: 公開ルール（先生条件・フラグ相性・終盤の発表軸）に基づく
  ソフト探索方策で終端（Step 10 またはゲームオーバー）まで進める。
- 終盤最適化: 視界がすべて確定する Step 8 以降は全探索で厳密解を返す。
"""
import math
import random
import time

TIME_BUDGET_SEC = 0.062
TOTAL_STEPS = 10
ACTION_DELTA = {"left": -1, "stay": 0, "right": 1}
UCB_C = 45.0
MAX_SIMS = 600


def _rollout_action(sim, rng: random.Random):
    """親選択と通常移動を分けて、ロールアウト中の合法手を選ぶ。"""
    legal = sim.legal_actions()
    if len(legal) == 1:
        return legal[0]

    if not sim.parent_chosen:
        # gacha_draw後は候補を増やす手と親を選ぶ手が同時に合法になる。
        # ルートでgacha_drawを評価した後は、増えた候補から親を選んで進行する。
        choices = [action for action in legal if action.startswith("choose_")]
        if not choices:
            return legal[0]

        values = []
        for action in choices:
            candidate = sim.clone()
            candidate.step(action)
            value = candidate.score() + (candidate.money - candidate.advance_debt) * 0.002
            if candidate.has_kakomon:
                value += 10.0
            if candidate.is_honest:
                value += 8.0
            if candidate.raised_hand:
                value += 10.0
            if candidate.students <= 4:
                value -= 15.0
            if candidate.gpa < 0.6:
                value -= 25.0
            values.append((action, value))
        best_value = max(value for _, value in values)
        best_choices = [action for action, value in values if value == best_value]
        return rng.choice(best_choices)

    step = sim.step_idx
    lane = sim.lane
    stu = sim.students
    gpa = sim.gpa
    mon = sim.money
    kak = sim.has_kakomon
    hon = sim.is_honest
    hand = sim.raised_hand
    row = sim.visible_rows[0]

    # Step 10 直前（step == 9）は発表ボーナスを厳密計算して最大軸を選ぶ
    if step == TOTAL_STEPS - 1:
        best_a = legal[0]
        best_b = float("-inf")
        for a in legal:
            nl = lane + ACTION_DELTA[a]
            if nl == 0:
                b = (80 if stu >= 25 else -30) + stu * 2
            elif nl == 1:
                b = (80 if gpa >= 1.5 else -30) + round(gpa * 45)
            else:
                b = (80 if mon >= 12000 else -30) + mon // 200
            if b > best_b:
                best_b = b
                best_a = a
        return best_a

    rem = TOTAL_STEPS - step
    best_a = legal[0]
    best_w = float("-inf")
    for a in legal:
        nl = lane + ACTION_DELTA[a]
        tid = row[nl]
        w = 0.0
        if tid == "prof_katsu":
            w = 35.0 + stu * 0.3 if stu >= 30 else (2.0 if kak else -45.0 - stu * 0.3)
        elif tid == "prof_ashi":
            w = 32.0 + stu * 0.2 if stu <= 15 else (0.0 if kak else -70.0)
        elif tid == "prof_ue":
            w = 45.0 if 15 <= stu <= 30 else (0.0 if kak else -65.0)
        elif tid == "prof_ari":
            w = 55.0 + stu * 0.2 if gpa >= 1.5 else (0.0 if kak else -60.0)
        elif tid == "prof_i":
            w = 35.0 if hon else (0.0 if kak else -50.0)
        elif tid == "prof_hosano":
            w = 75.0 + stu * 0.4 if hand else 10.0
        elif tid == "prof_tsune":
            w = -2.0 if kak else -80.0
        elif tid == "prof_ku":
            w = -18.0 if kak else 10.0
        elif tid == "prof_saga":
            w = -75.0 if kak else 28.0
        elif tid == "prof_moro":
            w = 24.0 + stu * 0.15 + gpa * 4.0
        elif tid == "prof_ki":
            w = 48.0 + (18.0 if not hon else 0.0)
        elif tid == "evt_library":
            w = 24.0 + (15.0 if not hon else 0.0) + (20.0 if gpa < 1.5 else 0.0) + stu * 0.25
        elif tid == "evt_senpai":
            w = 24.0 if not kak else 20.0
        elif tid == "evt_nomikai":
            if mon < 4000 or gpa <= 0.35:
                w = -999.0
            else:
                w = (26.0 if (16 <= stu < 30 or stu >= 20) else 6.0) - (16.0 if stu <= 14 else 0.0)
        elif tid == "evt_arbeit":
            if stu <= 3 or gpa <= 0.25:
                w = -999.0
            else:
                w = 28.0 if mon < 6000 else (18.0 if mon < 12000 else 10.0)
        elif tid == "evt_textbook":
            w = 38.0 if gpa < 1.5 else 24.0 + stu * 0.3
        elif tid == "evt_hand":
            w = 36.0 if not hand else 8.0
        elif tid == "evt_daihen":
            w = 4.0 if hon else 14.0

        if rem <= 3:
            if gpa >= 1.5 and nl == 1:
                w += 8.0
            elif stu >= 25 and nl == 0:
                w += 8.0
            elif mon >= 12000 and nl == 2:
                w += 8.0

        # 致命的な罠は避けつつ近い候補に多様性を持たせるソフト摂動
        w += rng.gauss(0.0, 5.0)
        if w > best_w:
            best_w = w
            best_a = a
    return best_a


def _exact_endgame_action(game, actions0):
    """Step 8 以降は視界が確定しているため全探索で厳密解を選ぶ。"""
    best_a = actions0[0]
    best_s = float("-inf")
    for a0 in actions0:
        g1 = game.clone()
        g1.step(a0)
        if g1.done():
            s = g1.score()
        else:
            s = float("-inf")
            for a1 in g1.legal_actions():
                g2 = g1.clone()
                g2.step(a1)
                if g2.score() > s:
                    s = g2.score()
        if s > best_s:
            best_s = s
            best_a = a0
    return best_a


def act(game):
    """UCB1 モンテカルロ探索により期待スコア最大の手を返す。"""
    actions0 = game.legal_actions()
    if len(actions0) == 1:
        return actions0[0]

    if game.parent_chosen and game.step_idx >= TOTAL_STEPS - 2:
        return _exact_endgame_action(game, actions0)

    # 移動フェーズは先2手（連鎖 Ripple 込み）、親選択フェーズは5親候補を展開
    if game.parent_chosen and len(game.visible_rows) >= 2:
        nodes = []
        for a0 in actions0:
            g1 = game.clone()
            g1.step(a0)
            if g1.done():
                nodes.append((a0, g1))
            else:
                for a1 in g1.legal_actions():
                    g2 = g1.clone()
                    g2.step(a1)
                    nodes.append((a0, g2))
    else:
        nodes = []
        for a0 in actions0:
            g1 = game.clone()
            g1.step(a0)
            nodes.append((a0, g1))

    n_nodes = len(nodes)
    totals = [0.0] * n_nodes
    counts = [0] * n_nodes
    rng = random.Random()
    deadline = time.perf_counter() + TIME_BUDGET_SEC
    total_sims = 0
    min_init = 3

    while time.perf_counter() < deadline or total_sims < n_nodes * min_init:
        if total_sims < n_nodes * min_init:
            idx = total_sims % n_nodes
        else:
            log_n = math.log(total_sims)
            best_ucb = float("-inf")
            idx = 0
            for i in range(n_nodes):
                ucb = (totals[i] / counts[i]) + UCB_C * math.sqrt(log_n / counts[i])
                if ucb > best_ucb:
                    best_ucb = ucb
                    idx = i

        _, base_g = nodes[idx]
        if base_g.done():
            sc = base_g.score()
        else:
            sim = base_g.clone()
            while not sim.done():
                sim.step(_rollout_action(sim, rng))
            sc = sim.score()

        totals[idx] += sc
        counts[idx] += 1
        total_sims += 1
        if total_sims >= MAX_SIMS:
            break

    max_c = max(counts)
    min_valid_visits = max(2, max_c // 4)
    best_a0 = actions0[0]
    best_val = float("-inf")
    for i, (a0, _) in enumerate(nodes):
        if counts[i] >= min_valid_visits:
            val = totals[i] / counts[i]
            if val > best_val:
                best_val = val
                best_a0 = a0
    return best_a0
