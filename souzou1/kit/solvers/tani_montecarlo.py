"""ソルバー3: ルート連動モンテカルロ・ロールアウト（期待値推定）型。

観測済みの t+1 と t+2 を確定展開（最大9つの2手先状態 s2、連鎖変化 Ripple 込み）し、
各 s2 から t+3 以降〜10ステップ目（卒研発表）までの未確定マップを
「ルート傾向（研究/人脈/実利）・状態フラグ反応・連鎖変化(Ripple)」の確率モデルで
動的に生成しながら多数ロールアウトを実行し、期待スコア最大の手を選ぶ。
"""
import random
import time

TIME_BUDGET_SEC = 0.065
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

PROF_SET = set(ALL_PROFESSORS)
EVENT_SET = set(ALL_EVENTS)


def _current_route(rs: int, rso: int, rm: int, bias: str) -> str:
    best = max(rs, rso, rm)
    if best <= 0:
        return "balanced"
    tied = []
    if rs == best:
        tied.append("study")
    if rso == best:
        tied.append("social")
    if rm == best:
        tied.append("money")
    if len(tied) == 1:
        return tied[0]
    if bias in tied:
        return bias
    return tied[0]


def _update_route(tile_id: str, rs: int, rso: int, rm: int, bias: str):
    if tile_id in ("evt_library", "evt_hand"):
        return rs + 2, rso, rm, "study"
    if tile_id in ("evt_nomikai", "evt_daihen"):
        return rs, rso + 2, rm, "social"
    if tile_id == "evt_arbeit":
        return rs, rso, rm + 2, "money"
    if tile_id == "evt_textbook":
        return rs + 1, rso, rm + 1, "study"
    if tile_id == "evt_senpai":
        return rs, rso + 1, rm + 1, "social"
    if tile_id in ("prof_ari", "prof_i", "prof_hosano", "prof_ashi"):
        return rs + 1, rso, rm, "study"
    if tile_id in ("prof_katsu", "prof_ue", "prof_tsune"):
        return rs, rso + 1, rm, "social"
    if tile_id in ("prof_moro", "prof_ki", "prof_ku", "prof_saga"):
        return rs, rso, rm + 1, "money"
    return rs, rso, rm, bias


def _weighted_sample(rng: random.Random, items, weights, k: int) -> list:
    pool_i = list(items)
    pool_w = list(weights)
    out = []
    for _ in range(min(k, len(pool_i))):
        tot = sum(pool_w)
        if tot <= 0.0:
            idx = rng.randrange(len(pool_i))
        else:
            r = rng.random() * tot
            acc = 0.0
            idx = len(pool_i) - 1
            for j, w in enumerate(pool_w):
                acc += w
                if acc >= r:
                    idx = j
                    break
        out.append(pool_i.pop(idx))
        pool_w.pop(idx)
    return out


def _generate_dynamic_row(
    rng: random.Random,
    target_step: int,
    route: str,
    m: int,
    g: float,
    c: int,
    kak: bool,
    hon: bool,
    hand: bool,
    appeared: set,
) -> list:
    """現在のルートと状態フラグに応じて target_step (3..9) の1段を生成する。"""
    if target_step >= TOTAL_STEPS:
        return ["pres_left", "pres_center", "pres_right"]

    n_prof = 1 if target_step <= 4 else 2

    pw = [1.0] * len(ALL_PROFESSORS)
    # 0:katsu, 1:ashi, 2:ue, 3:ari, 4:i, 5:hosano, 6:tsune, 7:ku, 8:saga, 9:moro, 10:ki
    if route == "study":
        pw[3] += 6.0
        pw[5] += 5.0
        pw[4] += 5.0
        pw[1] += 4.0 if target_step <= 6 else 2.0
        pw[9] += 2.0
    elif route == "social":
        pw[2] += 6.0 if target_step <= 7 else 3.0
        pw[0] += 6.0 if target_step >= 6 else 2.0
        pw[7] += 4.0
        pw[9] += 3.0
        pw[6] += 2.0
    elif route == "money":
        pw[8] += 5.0
        pw[9] += 5.0
        pw[3] += 4.0
        pw[2] += 4.0
        pw[7] += 2.0
    else:
        pw[2] += 3.0
        pw[3] += 3.0
        pw[9] += 3.0
        pw[4] += 3.0
        pw[7] += 2.0
        pw[1] += 2.0

    if not hon:
        pw[4] += 4.0
        pw[6] += 3.0
    if hand:
        pw[5] += 6.0
    if kak:
        pw[8] += 4.0
        pw[7] = 0.0
    if m <= 8 or g <= 0.70 or c < 3000:
        pw[10] = 4.0
    else:
        pw[10] = 0.0

    for idx, p in enumerate(ALL_PROFESSORS):
        if p in appeared:
            pw[idx] *= 0.05

    chosen_profs = _weighted_sample(rng, ALL_PROFESSORS, pw, n_prof)
    appeared.update(chosen_profs)
    row = [None, None, None]
    if "prof_tsune" in chosen_profs:
        row[(target_step - 1) % N_LANES] = "prof_tsune"
        chosen_profs.remove("prof_tsune")

    open_lanes = [i for i in range(N_LANES) if row[i] is None]
    rng.shuffle(open_lanes)
    for p in chosen_profs:
        row[open_lanes.pop()] = p

    # 0:library, 1:senpai, 2:nomikai, 3:arbeit, 4:textbook, 5:hand, 6:daihen
    if route == "study":
        ew = [6.0, 3.0, 1.0, 2.0, 5.0 if c >= 6000 else 1.0, 6.0, 1.0]
    elif route == "social":
        ew = [2.0, 4.0, 6.0, 3.0, 1.0, 1.0, 5.0]
    elif route == "money":
        ew = [3.0, 4.0, 1.0, 6.0, 6.0 if c >= 6000 else 1.0, 2.0, 2.0]
    else:
        ew = [3.0, 3.0, 3.0, 3.0, 3.0 if c >= 6000 else 1.0, 3.0, 2.0]
    if c < 6000:
        ew[3] += 3.0

    chosen_evts = _weighted_sample(rng, ALL_EVENTS, ew, len(open_lanes))
    for li, evt in zip(open_lanes, chosen_evts):
        row[li] = evt
    return row


def _apply_ripple_row(tile_id: str, lane: int, step_after: int, c: int, next_row: list) -> None:
    """次の段 next_row への連鎖変化(Ripple)をシミュレートする。"""
    if step_after >= TOTAL_STEPS - 1 or not next_row:
        return
    if tile_id == "evt_library":
        for i, tid in enumerate(next_row):
            if tid in ("evt_nomikai", "evt_daihen"):
                next_row[i] = "evt_hand"
                return
        for i, tid in enumerate(next_row):
            if tid in EVENT_SET and tid not in ("evt_hand", "evt_textbook"):
                next_row[i] = "evt_textbook" if (c >= 6000 and "evt_textbook" not in next_row) else "evt_hand"
                return
    elif tile_id == "evt_senpai":
        for i, tid in enumerate(next_row):
            if tid in PROF_SET and tid not in ("prof_moro", "prof_ki"):
                next_row[i] = "prof_moro"
                return
    elif tile_id == "evt_nomikai":
        if next_row[lane] in EVENT_SET:
            next_row[lane] = "prof_i"
            return
        for i, tid in enumerate(next_row):
            if tid in EVENT_SET and tid != "evt_arbeit":
                next_row[i] = "evt_arbeit"
                return
    elif tile_id == "evt_arbeit":
        if c >= 6000 and "evt_textbook" not in next_row:
            cands = [i for i, tid in enumerate(next_row) if tid in EVENT_SET]
            if cands:
                ti = next((i for i in cands if i != lane), cands[0])
                next_row[ti] = "evt_textbook"
    elif tile_id == "evt_textbook":
        if "prof_ari" not in next_row:
            if "prof_saga" in next_row:
                next_row[next_row.index("prof_saga")] = "prof_ari"
                return
            for i, tid in enumerate(next_row):
                if tid in EVENT_SET:
                    next_row[i] = "prof_ari"
                    return
    elif tile_id == "evt_hand":
        if "prof_hosano" not in next_row:
            evts = [i for i, tid in enumerate(next_row) if tid in EVENT_SET and i != lane]
            if evts:
                next_row[evts[0]] = "prof_hosano"
                return
            profs = [i for i, tid in enumerate(next_row) if tid in PROF_SET and i != lane]
            if profs:
                next_row[profs[0]] = "prof_hosano"
    elif tile_id == "evt_daihen":
        patrol = step_after % N_LANES
        if next_row[patrol] != "prof_tsune":
            next_row[patrol] = "prof_tsune"
    elif tile_id == "prof_ku":
        if "prof_saga" not in next_row:
            for i, tid in enumerate(next_row):
                if tid in EVENT_SET:
                    next_row[i] = "prof_saga"
                    return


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
    rs: int,
    rso: int,
    rm: int,
    bias: str,
):
    """高速ロールアウト用の純粋状態遷移関数。"""
    if step_after == TOTAL_STEPS:
        if next_lane == 0:
            tb = (80 if m >= 25 else -30) + m * 2
        elif next_lane == 1:
            tb = (80 if g >= 1.5 else -30) + round(g * 45)
        else:
            tb = (80 if c >= 12000 else -30) + c // 200
        score = max(0, round(m * g) + b + tb)
        return next_lane, m, g, c, kak, hon, hand, b, rs, rso, rm, bias, True, float(score)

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
            c += 2000
    elif tile_id == "evt_nomikai":
        m += 12
        g -= 0.25
        c -= 4000
        hon = False
    elif tile_id == "evt_arbeit":
        c += 8000
        g -= 0.15
        m -= 2
    elif tile_id == "evt_textbook":
        c -= 6000
        g += 0.4
    elif tile_id == "evt_hand":
        hand = True
        g += 0.1
    elif tile_id == "evt_daihen":
        m += 4
        c += 2000
        hon = False

    g = round(min(4.0, g), 2)
    rs, rso, rm, bias = _update_route(tile_id, rs, rso, rm, bias)
    if m <= 0 or g <= 0.0 or c < 0:
        go_score = max(0, step_after * 15 + max(0, b // 2))
        return next_lane, m, g, c, kak, hon, hand, b, rs, rso, rm, bias, True, float(go_score)

    return next_lane, m, g, c, kak, hon, hand, b, rs, rso, rm, bias, False, 0.0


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
    rs: int,
    rso: int,
    rm: int,
    bias: str,
) -> float:
    nl, nm, ng, nc, nkak, nhon, nhand, nb, nrs, nrso, nrm, _, done, score = _step_state(
        tile_id, next_lane, step_after, m, g, c, kak, hon, hand, b, rs, rso, rm, bias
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
        best_pres = max(best_pres, (80.0 if nc >= 12000 else -30.0) + nc * 0.005)

    v = nm * ng + nb + best_pres
    if nm <= 4:
        v -= (5 - nm) * 18.0
    if ng < 0.65:
        v -= (0.65 - ng) * 160.0
    if nc < 4000:
        v -= (4000 - nc) * 0.008
    if rem > 1:
        if nkak:
            v += 18.0 * (rem / 8.0) + 6.0
        if nhon:
            v += 12.0 * (rem / 8.0) + 4.0
        if nhand:
            v += 24.0 * (rem / 8.0) + 8.0
        # ルート特化と連鎖コンボへの期待値ボーナス
        if tile_id == "evt_hand":
            v += 22.0
        elif tile_id == "evt_arbeit" and nc >= 6000:
            v += 10.0
        elif tile_id == "evt_daihen":
            v -= 16.0
        # ルート軸に沿った育成シナジー
        if nrs >= nrso and nrs >= nrm and nm <= 15:
            v += 12.0
        elif nrso > nrs and nrso >= nrm and nm >= 15:
            v += 10.0
    if rem >= 3 and nl == 1:
        v += 4.0
    return v


def _simulate_from_s2(st: tuple, step2: int, first_row, rng: random.Random) -> float:
    """s2 から選択連動の動的マップ生成＋Rippleを回しながら Step 10 までロールアウトする。"""
    lane, m, g, c, kak, hon, hand, b, rs, rso, rm, bias, init_appeared = st
    appeared = set(init_appeared)
    route = _current_route(rs, rso, rm, bias)
    if first_row is not None:
        next_row = list(first_row)
    else:
        next_row = _generate_dynamic_row(rng, step2 + 1, route, m, g, c, kak, hon, hand, appeared)

    for s_next in range(step2 + 1, TOTAL_STEPS):
        best_next = None
        best_val = -1e18
        candidates = []
        for delta in (-1, 0, 1):
            nl = lane + delta
            if not (0 <= nl < N_LANES):
                continue
            tid = next_row[nl]
            if tid == "evt_textbook" and c < 6000:
                continue
            val = _rollout_eval_tile(tid, nl, s_next, m, g, c, kak, hon, hand, b, rs, rso, rm, bias)
            candidates.append((nl, tid, val))
            if val > best_val:
                best_val = val
                best_next = (nl, tid)

        chosen_nl, chosen_tid = best_next

        lane, m, g, c, kak, hon, hand, b, rs, rso, rm, bias, done, score = _step_state(
            chosen_tid, chosen_nl, s_next, m, g, c, kak, hon, hand, b, rs, rso, rm, bias
        )
        if done:
            return score

        # 次に見えている段はここでは未生成なので、s_next+1 を生成してからRipple適用
        route = _current_route(rs, rso, rm, bias)
        next_row = _generate_dynamic_row(rng, s_next + 1, route, m, g, c, kak, hon, hand, appeared)
        _apply_ripple_row(chosen_tid, chosen_nl, s_next, c, next_row)

    best_final = 0.0
    for delta in (-1, 0, 1):
        nl = lane + delta
        if 0 <= nl < N_LANES:
            _, _, _, _, _, _, _, _, _, _, _, _, _, sc = _step_state(
                "", nl, TOTAL_STEPS, m, g, c, kak, hon, hand, b, rs, rso, rm, bias
            )
            if sc > best_final:
                best_final = sc
    return best_final


def _extract_state(obs: dict, game) -> tuple:
    return (
        obs["lane"],
        obs["students"],
        obs["gpa"],
        obs["money"],
        obs["has_kakomon"],
        obs["is_honest"],
        obs["raised_hand"],
        obs["bonus_total"],
        obs["route_study"],
        obs["route_social"],
        obs["route_money"],
        getattr(game, "last_route_bias", "balanced"),
        frozenset(obs.get("appeared_profs", ())),
    )


def act(game):
    actions0 = game.legal_actions()
    if len(actions0) == 1:
        return actions0[0]

    obs0 = game.observe()
    step0 = obs0["step"]

    # Step 10 直前は確定計算で即決
    if step0 == TOTAL_STEPS - 1:
        best_a = actions0[0]
        best_s = -1e18
        for a in actions0:
            g1 = game.clone()
            g1.step(a)
            s = g1.score()
            if s > best_s:
                best_s = s
                best_a = a
        return best_a

    # game.clone() + step() で先2ステップ(Ripple込み)を確定展開
    parent_phase = not obs0.get("parent_chosen", True)
    has_step2 = len(obs0["visible_steps"]) >= 2
    branches = {}
    for a0 in actions0:
        g1 = game.clone()
        g1.step(a0)
        if g1.done():
            branches[a0] = [(None, 0, None, True, g1.score())]
            continue
        if not has_step2 or g1.step_idx == TOTAL_STEPS - 1:
            if g1.step_idx == TOTAL_STEPS - 1:
                best_s10 = max(
                    (
                        (lambda c: (c.step(a1), c.score())[1])(g1.clone())
                        for a1 in g1.legal_actions()
                    ),
                    default=0.0,
                )
                branches[a0] = [(None, 0, None, True, best_s10)]
            else:
                g1_obs = g1.observe()
                branches[a0] = [(_extract_state(g1_obs, g1), g1_obs["step"], None, False, 0.0)]
            continue

        sub = []
        for a1 in g1.legal_actions():
            g2 = g1.clone()
            g2.step(a1)
            if g2.done():
                sub.append((None, 0, None, True, g2.score()))
            else:
                g2_obs = g2.observe()
                first_r = list(g2_obs["visible_steps"][0]) if (parent_phase and g2_obs["visible_steps"]) else None
                sub.append((_extract_state(g2_obs, g2), g2_obs["step"], first_r, False, 0.0))
        branches[a0] = sub

    s2_nodes = []
    for a0, sub in branches.items():
        for idx, (st, s2_step, first_r, is_done, sc) in enumerate(sub):
            if not is_done:
                s2_nodes.append((a0, idx, st, s2_step, first_r))

    if not s2_nodes:
        best_a = actions0[0]
        best_v = -1e18
        for a0, sub in branches.items():
            v = max(sc for _, _, _, _, sc in sub)
            if v > best_v:
                best_v = v
                best_a = a0
        return best_a

    totals = {(a0, idx): 0.0 for a0, idx, _, _, _ in s2_nodes}
    n_sims = 0
    rng = random.Random()
    deadline = time.perf_counter() + TIME_BUDGET_SEC

    while time.perf_counter() < deadline or n_sims < 25:
        rng_state = rng.getstate()
        for a0, idx, st, s2_step, first_r in s2_nodes:
            rng.setstate(rng_state)
            totals[(a0, idx)] += _simulate_from_s2(st, s2_step, first_r, rng)
        n_sims += 1
        if (not parent_phase and step0 + 3 >= TOTAL_STEPS) or n_sims >= 300:
            break

    best_a0 = actions0[0]
    best_expected = -1e18
    for a0, sub in branches.items():
        best_sub = -1e18
        for idx, (_, _, _, is_done, sc) in enumerate(sub):
            val = sc if is_done else (totals[(a0, idx)] / n_sims)
            if val > best_sub:
                best_sub = val
        if best_sub > best_expected:
            best_expected = best_sub
            best_a0 = a0

    return best_a0
