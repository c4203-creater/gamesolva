"""ソルバー3: モンテカルロ・ロールアウト（確率モデル補完・期待値推定）型。

観測済みの t+1 と t+2 を確定情報として展開（最大9つの2手先状態 s2）し、
各 s2 から t+3 以降〜10ステップ目（卒研発表）までの未確定マスと
未出現先生の残りプールを確率モデルで補完して多数ロールアウトを実行。
共通乱数(CRN)を用いて各経路の期待スコアを高精度に推定し、最良の初手を選ぶ。
"""
import random
import time

TIME_BUDGET_SEC = 0.068
TOTAL_STEPS = 10
N_LANES = 3
ACTIONS = ("left", "stay", "right")
ACTION_DELTA = {"left": -1, "stay": 0, "right": 1}

ALL_PROFESSORS = (
    "prof_katsu",
    "prof_ashi",
    "prof_ue",
    "prof_ari",
    "prof_i",
    "prof_hosano",
    "prof_tsune",
    "prof_ku",
    "prof_saga",
    "prof_moro",
    "prof_ki",
)

ALL_EVENTS = (
    "evt_library",
    "evt_senpai",
    "evt_nomikai",
    "evt_arbeit",
    "evt_textbook",
    "evt_hand",
    "evt_daihen",
)


def _step_state(
    tile_id: str,
    next_lane: int,
    step_after: int,
    m: int,
    g: float,
    c: int,
    kak: bool,
    hon: bool,
    hand: bool,
    b: int,
):
    """高速ロールアウト用の純粋状態遷移関数。"""
    if step_after == TOTAL_STEPS:
        if next_lane == 0:
            tb = (80 if m >= 25 else -30) + m * 2
        elif next_lane == 1:
            tb = (80 if g >= 1.5 else -30) + round(g * 45)
        else:
            tb = (80 if c >= 120 else -30) + c // 2
        score = max(0, round(m * g) + b + tb)
        return next_lane, m, g, c, kak, hon, hand, b, True, float(score)

    if tile_id == "prof_katsu":
        if m >= 30:
            m += 5
            b += 20
        elif kak:
            kak = False
        else:
            g -= 0.3
            b -= 10
    elif tile_id == "prof_ashi":
        if m <= 15:
            g += 0.2
            b += 20
        elif kak:
            kak = False
        else:
            m = max(1, m // 2)
            b -= 15
    elif tile_id == "prof_ue":
        if 15 <= m <= 30:
            g += 0.2
            b += 35
        elif kak:
            kak = False
        else:
            m -= 8
            g -= 0.2
            b -= 15
    elif tile_id == "prof_ari":
        if g >= 1.5:
            g += 0.2
            b += 45
        elif kak:
            kak = False
        else:
            g -= 0.4
            b -= 20
    elif tile_id == "prof_i":
        if hon:
            g += 0.25
            b += 20
        elif kak:
            kak = False
        else:
            g -= 0.35
            b -= 20
    elif tile_id == "prof_hosano":
        if hand:
            hand = False
            g += 0.4
            b += 50
        else:
            b += 10
    elif tile_id == "prof_tsune":
        if kak:
            kak = False
        else:
            m = m // 2
            g -= 0.25
            b -= 20
    elif tile_id == "prof_ku":
        kak = True
        g -= 0.15
        b += 15
    elif tile_id == "prof_saga":
        if kak:
            kak = False
            g -= 0.45
            b -= 30
        else:
            b += 25
    elif tile_id == "prof_moro":
        m += 5
        g += 0.1
        b += 15
    elif tile_id == "prof_ki":
        m += 8
        g += 0.25
        b += 30
        hon = True
    elif tile_id == "evt_library":
        g += 0.3
        hon = True
    elif tile_id == "evt_senpai":
        if not kak:
            kak = True
        else:
            g += 0.1
            c += 20
    elif tile_id == "evt_nomikai":
        m += 12
        g -= 0.25
        c -= 40
        hon = False
    elif tile_id == "evt_arbeit":
        c += 80
        g -= 0.15
        m -= 2
    elif tile_id == "evt_textbook":
        c -= 60
        g += 0.4
    elif tile_id == "evt_hand":
        hand = True
        g += 0.1
    elif tile_id == "evt_daihen":
        m += 4
        c += 20
        hon = False

    g = round(g, 2)
    if m <= 0 or g <= 0.0 or c < 0:
        go_score = max(0, step_after * 15 + max(0, b // 2))
        return next_lane, m, g, c, kak, hon, hand, b, True, float(go_score)

    return next_lane, m, g, c, kak, hon, hand, b, False, 0.0


def _rollout_eval_tile(
    tile_id: str,
    next_lane: int,
    step_after: int,
    m: int,
    g: float,
    c: int,
    kak: bool,
    hon: bool,
    hand: bool,
    b: int,
) -> float:
    nl, nm, ng, nc, nkak, nhon, nhand, nb, done, score = _step_state(
        tile_id, next_lane, step_after, m, g, c, kak, hon, hand, b
    )
    if done:
        if step_after < TOTAL_STEPS:
            return -1000.0 + score
        return score

    rem = TOTAL_STEPS - step_after
    best_pres = -1e9
    if abs(0 - nl) <= rem:
        best_pres = max(best_pres, (80.0 if nm >= 25 else -30.0) + nm * 2.0)
    if abs(1 - nl) <= rem:
        best_pres = max(best_pres, (80.0 if ng >= 1.5 else -30.0) + ng * 45.0)
    if abs(2 - nl) <= rem:
        best_pres = max(best_pres, (80.0 if nc >= 120 else -30.0) + nc * 0.5)

    v = nm * ng + nb + best_pres
    if nm <= 4:
        v -= (5 - nm) * 18.0
    if ng < 0.65:
        v -= (0.65 - ng) * 160.0
    if nc < 40:
        v -= (40 - nc) * 0.8
    if rem > 1:
        if nkak:
            v += 18.0 * (rem / 8.0) + 6.0
        if nhon:
            v += 12.0 * (rem / 8.0) + 4.0
        if nhand:
            v += 20.0 * (rem / 8.0) + 6.0
    if rem >= 3 and nl == 1:
        v += 4.0
    return v


def _generate_future_rows(
    rng: random.Random,
    start_step: int,
    remaining_profs: list,
) -> list:
    """確率モデルに従い start_step..9 の未観測マップを1サンプル生成する。"""
    pool = list(remaining_profs)
    rows = []
    for s in range(start_step, TOTAL_STEPS):
        row = [None, None, None]
        n_prof = rng.choices((0, 1, 2), weights=(15, 65, 20), k=1)[0]
        n_prof = min(n_prof, len(pool))
        chosen = rng.sample(pool, n_prof)
        for p in chosen:
            pool.remove(p)

        if "prof_tsune" in chosen:
            row[(s - 1) % N_LANES] = "prof_tsune"
            chosen.remove("prof_tsune")

        open_lanes = [i for i in range(N_LANES) if row[i] is None]
        rng.shuffle(open_lanes)
        for p in chosen:
            row[open_lanes.pop()] = p

        evts = rng.sample(ALL_EVENTS, len(open_lanes))
        for li, evt in zip(open_lanes, evts):
            row[li] = evt
        rows.append(row)
    return rows


def _simulate_from_s2(
    step2: int,
    lane2: int,
    m2: int,
    g2: float,
    c2: int,
    kak2: bool,
    hon2: bool,
    hand2: bool,
    b2: int,
    future_rows: list,
    rng: random.Random,
) -> float:
    """s2 から卒研発表（Step 10）まで1回ロールアウトする。"""
    lane, m, g, c, kak, hon, hand, b = lane2, m2, g2, c2, kak2, hon2, hand2, b2
    for offset, row in enumerate(future_rows):
        s_next = step2 + 1 + offset
        best_next = None
        best_val = -1e18
        candidates = []
        for delta in (-1, 0, 1):
            nl = lane + delta
            if not (0 <= nl < N_LANES):
                continue
            tid = row[nl]
            if tid == "evt_textbook" and c < 60:
                continue
            val = _rollout_eval_tile(tid, nl, s_next, m, g, c, kak, hon, hand, b)
            candidates.append((nl, tid, val))
            if val > best_val:
                best_val = val
                best_next = (nl, tid)

        # 微小探索ノイズ（ただし明らかなゲームオーバー手は除外）
        safe = [x for x in candidates if x[2] > -500.0]
        if safe and rng.random() < 0.08:
            chosen_nl, chosen_tid, _ = rng.choice(safe)
        else:
            chosen_nl, chosen_tid = best_next

        lane, m, g, c, kak, hon, hand, b, done, score = _step_state(
            chosen_tid, chosen_nl, s_next, m, g, c, kak, hon, hand, b
        )
        if done:
            return score

    # Step 10（卒研発表）: 到達可能なレーンの最大値を選ぶ
    best_final = 0.0
    for delta in (-1, 0, 1):
        nl = lane + delta
        if 0 <= nl < N_LANES:
            _, _, _, _, _, _, _, _, _, sc = _step_state(
                "", nl, TOTAL_STEPS, m, g, c, kak, hon, hand, b
            )
            if sc > best_final:
                best_final = sc
    return best_final


def act(game):
    actions0 = game.legal_actions()
    if len(actions0) == 1:
        return actions0[0]

    # Step 10 直前は確定計算で即決
    if game.step_idx == TOTAL_STEPS - 1:
        best_a = actions0[0]
        best_s = -1e18
        for a in actions0:
            nl = game.lane + ACTION_DELTA[a]
            _, _, _, _, _, _, _, _, _, sc = _step_state(
                "", nl, TOTAL_STEPS, game.students, game.gpa, game.money,
                game.has_kakomon, game.is_honest, game.raised_hand, game.bonus_total
            )
            if sc > best_s:
                best_s = sc
                best_a = a
        return best_a

    obs = game.observe()
    vis = obs["visible_steps"]
    row0 = vis[0]
    row1 = vis[1] if len(vis) >= 2 else None

    # まだ出現していない先生のリスト（公開履歴＋視界から特定）
    remaining_profs = list(game.remaining_professors)

    # 先2ステップの合法分岐を列挙: branches[a0] = list of s2 states
    branches = {}
    for a0 in actions0:
        nl1 = game.lane + ACTION_DELTA[a0]
        s1 = _step_state(
            row0[nl1], nl1, game.step_idx + 1,
            game.students, game.gpa, game.money,
            game.has_kakomon, game.is_honest, game.raised_hand, game.bonus_total,
        )
        if s1[8]:  # done at step 1
            branches[a0] = [(s1, True)]
            continue
        if row1 is None or game.step_idx + 1 == TOTAL_STEPS - 1:
            # step 8 -> 次が step 9 (row1 is None ではないが次が Step 10)
            if game.step_idx + 1 == TOTAL_STEPS - 1:
                best_s10 = 0.0
                for d1 in (-1, 0, 1):
                    nl2 = s1[0] + d1
                    if 0 <= nl2 < N_LANES:
                        _, _, _, _, _, _, _, _, _, sc = _step_state(
                            "", nl2, TOTAL_STEPS, s1[1], s1[2], s1[3],
                            s1[4], s1[5], s1[6], s1[7]
                        )
                        if sc > best_s10:
                            best_s10 = sc
                branches[a0] = [((*s1[:9], best_s10), True)]
            else:
                branches[a0] = [(s1, False)]
            continue

        sub = []
        for a1 in ACTIONS:
            nl2 = s1[0] + ACTION_DELTA[a1]
            if not (0 <= nl2 < N_LANES):
                continue
            tid2 = row1[nl2]
            if tid2 == "evt_textbook" and s1[3] < 60:
                continue
            s2 = _step_state(
                tid2, nl2, game.step_idx + 2,
                s1[1], s1[2], s1[3], s1[4], s1[5], s1[6], s1[7],
            )
            sub.append((s2, s2[8]))
        branches[a0] = sub

    # 全2手先ノードに対して共通乱数で多数ロールアウトを実行
    s2_nodes = []
    for a0, sub in branches.items():
        for idx, (st, is_done) in enumerate(sub):
            if not is_done:
                s2_nodes.append((a0, idx, st))

    # すでに Step 10 まで確定している終盤（Step 8以降）は即決
    if not s2_nodes:
        best_a = actions0[0]
        best_v = -1e18
        for a0, sub in branches.items():
            v = max(st[9] for st, _ in sub)
            if v > best_v:
                best_v = v
                best_a = a0
        return best_a

    totals = {(a0, idx): 0.0 for a0, idx, _ in s2_nodes}
    n_sims = 0
    rng = random.Random()
    deadline = time.perf_counter() + TIME_BUDGET_SEC
    start_future_step = game.step_idx + 3

    while time.perf_counter() < deadline or n_sims < 20:
        future_rows = _generate_future_rows(rng, start_future_step, remaining_profs)
        for a0, idx, st in s2_nodes:
            score = _simulate_from_s2(
                game.step_idx + 2,
                st[0], st[1], st[2], st[3], st[4], st[5], st[6], st[7],
                future_rows,
                rng,
            )
            totals[(a0, idx)] += score
        n_sims += 1
        if start_future_step >= TOTAL_STEPS or n_sims >= 400:
            break

    best_a0 = actions0[0]
    best_expected = -1e18
    for a0, sub in branches.items():
        best_sub = -1e18
        for idx, (st, is_done) in enumerate(sub):
            val = st[9] if is_done else (totals[(a0, idx)] / n_sims)
            if val > best_sub:
                best_sub = val
        if best_sub > best_expected:
            best_expected = best_sub
            best_a0 = a0

    return best_a0
