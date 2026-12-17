"""『爆増！単位＆学生軍団ランナー ～卒研発表を突破せよ～』

詳細仕様:
- 開始時: 同じseedで先2ステップ(Step 1, Step 2)を見た上で、5種類の「親（初期ビルド）」から1つを選択する。
- 全ランク横並び個性型: SSR〜Nは基礎値の優劣ではなく尖った長所と弱点のトレードオフを持つ。
- ステップ: 0 (スタート, lane=1) から 10 (卒研発表) までの全10移動ターン。
- 行動: 親選択時は 5種類の親ID / 移動時は "left" / "stay" / "right"（レーン端および資金不足の有料マスは選択不可）。
- 視界制限: 観測できるのは先2ステップ (t+1, t+2) のみ。t+3 以降は非公開。
- 選択連動マップ:
  1) 連鎖変化(Ripple): t+1 の選択が、見えている t+2 のマスを確定的に変化させる。
  2) ルート傾向(Route): 行動・先生の選択で研究/人脈/実利ルートが育ち、t+3以降の出現傾向が変化する。
- ゲームオーバー条件: students <= 0 / gpa <= 0.0 / money < 0 のいずれか。
- 10ステップ目: 左(共同=人数重視) / 中(理論=GPA重視) / 右(実装=資金重視)。
"""
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from api import GameBase

TOTAL_STEPS = 10
N_LANES = 3
MAX_GPA = 4.0
ACTIONS = ("left", "stay", "right")
ACTION_DELTA = {"left": -1, "stay": 0, "right": 1}
GACHA_COSTS = (0, 30, 70, 120, 180, 250, 330, 420, 520, 630)


class ParentSpec(NamedTuple):
    parent_id: str
    label: str
    students: int
    gpa: float
    money: int
    has_kakomon: bool
    is_honest: bool
    raised_hand: bool
    summary: str


# 全ランク横並び個性型（5種類の選べる親ビルド）
PARENTS: Dict[str, ParentSpec] = {
    "parent_ssr": ParentSpec(
        "parent_ssr",
        "SSR(財閥・炎上型)",
        31,
        0.95,
        25000,
        False,
        False,
        False,
        "人数31・GPA0.95・資金25,000円・態度不良（高資金＆大人数で勝○突破済だがGPA低め＆態度不良）",
    ),
    "parent_sr": ParentSpec(
        "parent_sr",
        "SR(特待・少数精鋭)",
        8,
        1.60,
        4000,
        False,
        True,
        True,
        "人数8・GPA1.60・資金4,000円・挙手済（高GPA＆挙手だが人数・資金が少ない）",
    ),
    "parent_youkya": ParentSpec(
        "parent_youkya",
        "R(陽キャ・人脈型)",
        24,
        1.20,
        15000,
        False,
        False,
        False,
        "人数24・GPA1.20・資金15,000円・態度不良（境界突破＆共同発表目前だがGPAやや低め＆態度不良）",
    ),
    "parent_gariben": ParentSpec(
        "parent_gariben",
        "R(ガリ勉・過去問型)",
        6,
        1.50,
        6000,
        True,
        True,
        False,
        "人数6・GPA1.50・資金6,000円・過去問有（過去問＆高GPAだが人数最小＆傾向変更注意）",
    ),
    "parent_n": ParentSpec(
        "parent_n",
        "N(標準・バランス型)",
        15,
        1.35,
        12000,
        False,
        True,
        False,
        "人数15・GPA1.35・資金12,000円・真面目（少人数・境界どちらも対応できる標準型）",
    ),
}

ROUTE_LABELS: Dict[str, str] = {
    "balanced": "均衡",
    "study": "研究",
    "social": "人脈",
    "money": "実利",
}


class TileSpec(NamedTuple):
    tile_id: str
    name: str
    kind: str  # "prof", "event", "pres"
    summary: str
    cost_money: int = 0


# 全11タイプの先生
PROFESSORS: Dict[str, TileSpec] = {
    "prof_katsu": TileSpec(
        "prof_katsu",
        "勝○先生(大人数)",
        "prof",
        "人数>=30で人数+5・B+20 / 未満は過去問回避かGPA-0.3・B-10",
    ),
    "prof_ashi": TileSpec(
        "prof_ashi",
        "芦○先生(少人数)",
        "prof",
        "人数<=15でGPA+0.2・B+20 / 超過は過去問回避か人数半減・B-15",
    ),
    "prof_ue": TileSpec(
        "prof_ue",
        "上○先生(境界)",
        "prof",
        "15<=人数<=30でGPA+0.2・B+35 / 範囲外は過去問回避か人数-8・GPA-0.2・B-15",
    ),
    "prof_ari": TileSpec(
        "prof_ari",
        "有○先生(テスト)",
        "prof",
        "GPA>=1.5でGPA+0.2・B+45 / 未満は過去問回避かGPA-0.4・B-20",
    ),
    "prof_i": TileSpec(
        "prof_i",
        "伊○○先生(態度)",
        "prof",
        "真面目ならGPA+0.25・B+20 / 不良は過去問回避かGPA-0.35・B-20",
    ),
    "prof_hosano": TileSpec(
        "prof_hosano",
        "H○san○先生(挙手)",
        "prof",
        "挙手ありなら消費しGPA+0.4・B+50 / なしならB+10",
    ),
    "prof_tsune": TileSpec(
        "prof_tsune",
        "常○先生(巡回)",
        "prof",
        "巡回レーン((step-1)%3)に配置。踏むと過去問回避か人数半減・GPA-0.25・B-20",
    ),
    "prof_ku": TileSpec(
        "prof_ku",
        "久○先生(過去問)",
        "prof",
        "通過で過去問入手・GPA-0.15・B+15",
    ),
    "prof_saga": TileSpec(
        "prof_saga",
        "嵯○先生(傾向変更)",
        "prof",
        "過去問ありだと裏目(消費・GPA-0.45・B-30) / なしならB+25",
    ),
    "prof_moro": TileSpec(
        "prof_moro",
        "諸○先生(オンデマ)",
        "prof",
        "安全通過: 人数+5・GPA+0.1・B+15",
    ),
    "prof_ki": TileSpec(
        "prof_ki",
        "木○先生(救済)",
        "prof",
        "無条件救済: 人数+8・GPA+0.25・B+30・真面目=True",
    ),
}

# 行動・イベントマス
EVENTS: Dict[str, TileSpec] = {
    "evt_library": TileSpec(
        "evt_library",
        "図書館で自習",
        "event",
        "GPA+0.3・真面目=True",
    ),
    "evt_senpai": TileSpec(
        "evt_senpai",
        "先輩と仲良くなる",
        "event",
        "過去問入手(所持済ならGPA+0.1・+2,000円)",
    ),
    "evt_nomikai": TileSpec(
        "evt_nomikai",
        "飲み会に行く",
        "event",
        "人数+12・GPA-0.25・-4,000円・真面目=False",
    ),
    "evt_arbeit": TileSpec(
        "evt_arbeit",
        "バイトに行く",
        "event",
        "+8,000円・GPA-0.15・人数-2",
    ),
    "evt_textbook": TileSpec(
        "evt_textbook",
        "課金教材を買う",
        "event",
        "-6,000円・GPA+0.4(所持金6,000円未満は不可)",
        cost_money=6000,
    ),
    "evt_hand": TileSpec(
        "evt_hand",
        "挙手・積極参加",
        "event",
        "挙手=True・GPA+0.1",
    ),
    "evt_daihen": TileSpec(
        "evt_daihen",
        "代返・サボり",
        "event",
        "人数+4・+2,000円・真面目=False",
    ),
}

PRESENTATIONS: Dict[str, TileSpec] = {
    "pres_left": TileSpec(
        "pres_left",
        "共同発表(人数重視)",
        "pres",
        "人数>=25で+80(未満-30) + 人数×2",
    ),
    "pres_center": TileSpec(
        "pres_center",
        "理論発表(GPA重視)",
        "pres",
        "GPA>=1.5で+80(未満-30) + round(GPA×45)",
    ),
    "pres_right": TileSpec(
        "pres_right",
        "実装発表(資金重視)",
        "pres",
        "お金>=12,000円で+80(未満-30) + お金//200",
    ),
}

ALL_TILES: Dict[str, TileSpec] = {**PROFESSORS, **EVENTS, **PRESENTATIONS}
PRESENTATION_ROW = ["pres_left", "pres_center", "pres_right"]


def compute_thesis_bonus(lane: int, students: int, gpa: float, money: int) -> int:
    """10ステップ目「卒研発表」のボーナス点を計算する。"""
    if lane == 0:
        base = 80 if students >= 25 else -30
        return base + students * 2
    if lane == 1:
        base = 80 if gpa >= 1.5 else -30
        return base + round(gpa * 45)
    base = 80 if money >= 12000 else -30
    return base + money // 200


def compute_clear_score(students: int, gpa: float, bonus_total: int, thesis_bonus: int) -> float:
    return float(max(0, round(students * gpa) + bonus_total + thesis_bonus))


def compute_gameover_score(reached_step: int, bonus_total: int) -> float:
    return float(max(0, reached_step * 15 + max(0, bonus_total // 2)))


def _rank_from_thresholds(val: float, thresholds: Tuple[float, float, float, float]) -> str:
    s_th, a_th, b_th, c_th = thresholds
    if val >= s_th:
        return "S"
    if val >= a_th:
        return "A"
    if val >= b_th:
        return "B"
    if val >= c_th:
        return "C"
    return "D"


def gpa_stage_info(gpa: float) -> Tuple[int, str]:
    """GPA (0.00〜4.00) を 0〜4 の5段階評価に換算する。"""
    if gpa >= 3.5:
        return 4, "4:秀"
    if gpa >= 2.5:
        return 3, "3:優"
    if gpa >= 1.5:
        return 2, "2:良"
    if gpa >= 0.5:
        return 1, "1:可"
    return 0, "0:不可"


class Game(GameBase):
    def reset(self, seed: int) -> None:
        super().reset(seed)
        # ガチャの乱数消費がコース生成に影響しないよう独立させる。
        import random
        self.seed = seed
        self.course_rng = self.rng
        self.gacha_rng = random.Random((seed ^ 0x5A17C0DE) & 0xFFFFFFFF)
        self.rng = self.course_rng
        self.gacha_count = 0
        self.advance_debt = 0
        self.gacha_candidates: List[str] = []
        self.parent_chosen: bool = False
        self.oyagacha_rank: str = "未選択"
        self.step_idx: int = 0
        self.lane: int = 1  # 初期位置: 中央 (1)
        self.students: int = 0
        self.gpa: float = 0.0
        self.money: int = 0
        self.has_kakomon: bool = False
        self.is_honest: bool = True
        self.raised_hand: bool = False
        self.bonus_total: int = 0
        self.thesis_bonus: int = 0
        self.gameover_reason: Optional[str] = None
        self.cleared: bool = False
        self.route_study: int = 0
        self.route_social: int = 0
        self.route_money: int = 0
        self.last_route_bias: str = "balanced"
        self.last_ripple: Optional[str] = None
        self.appeared_profs: List[str] = []
        self.history: List[str] = []
        self.last_event: Optional[Dict[str, object]] = None

        # 視界制限: 先2ステップ (step 1 と step 2) のみ生成して公開
        self.visible_rows: List[List[str]] = [
            self._generate_row(1),
            self._generate_row(2),
        ]

    def current_route(self) -> str:
        """現在の選択履歴に基づく優勢ルートを返す。"""
        scores = {
            "study": self.route_study,
            "social": self.route_social,
            "money": self.route_money,
        }
        best_val = max(scores.values())
        if best_val <= 0:
            return "balanced"
        tied = [k for k, v in scores.items() if v == best_val]
        if len(tied) == 1:
            return tied[0]
        if self.last_route_bias in tied:
            return self.last_route_bias
        for k in ("study", "social", "money"):
            if k in tied:
                return k
        return "balanced"

    def _update_route(self, tile_id: str) -> None:
        """踏んだマスに応じて将来のマップ生成傾向（ルート）を更新する。"""
        if tile_id in ("evt_library", "evt_hand"):
            self.route_study += 2
            self.last_route_bias = "study"
        elif tile_id in ("evt_nomikai", "evt_daihen"):
            self.route_social += 2
            self.last_route_bias = "social"
        elif tile_id == "evt_arbeit":
            self.route_money += 2
            self.last_route_bias = "money"
        elif tile_id == "evt_textbook":
            self.route_study += 1
            self.route_money += 1
            self.last_route_bias = "study"
        elif tile_id == "evt_senpai":
            self.route_social += 1
            self.route_money += 1
            self.last_route_bias = "social"
        elif tile_id in ("prof_ari", "prof_i", "prof_hosano", "prof_ashi"):
            self.route_study += 1
            self.last_route_bias = "study"
        elif tile_id in ("prof_katsu", "prof_ue", "prof_tsune"):
            self.route_social += 1
            self.last_route_bias = "social"
        elif tile_id in ("prof_moro", "prof_ki", "prof_ku", "prof_saga"):
            self.route_money += 1
            self.last_route_bias = "money"

    def _weighted_sample_without_replacement(
        self, items: Sequence[str], weights: Sequence[float], k: int
    ) -> List[str]:
        pool_items = list(items)
        pool_weights = [max(0.0, float(w)) for w in weights]
        chosen: List[str] = []
        for _ in range(min(k, len(pool_items))):
            total = sum(pool_weights)
            if total <= 0.0:
                idx = self.rng.randrange(len(pool_items))
            else:
                pick = self.rng.choices(range(len(pool_items)), weights=pool_weights, k=1)[0]
                idx = pick
            chosen.append(pool_items.pop(idx))
            pool_weights.pop(idx)
        return chosen

    def _prof_weights(self, target_step: int, route: str) -> Dict[str, float]:
        w: Dict[str, float] = {k: 1.0 for k in PROFESSORS}
        if route == "study":
            w["prof_ari"] += 6.0
            w["prof_hosano"] += 5.0
            w["prof_i"] += 5.0
            w["prof_ashi"] += 4.0 if target_step <= 6 else 2.0
            w["prof_moro"] += 2.0
        elif route == "social":
            w["prof_ue"] += 6.0 if target_step <= 7 else 3.0
            w["prof_katsu"] += 6.0 if target_step >= 6 else 2.0
            w["prof_ku"] += 4.0
            w["prof_moro"] += 3.0
            w["prof_tsune"] += 2.0
        elif route == "money":
            w["prof_saga"] += 5.0
            w["prof_moro"] += 5.0
            w["prof_ari"] += 4.0
            w["prof_ue"] += 4.0
            w["prof_ku"] += 2.0
        else:
            w["prof_ue"] += 3.0
            w["prof_ari"] += 3.0
            w["prof_moro"] += 3.0
            w["prof_i"] += 3.0
            w["prof_ku"] += 2.0
            w["prof_ashi"] += 2.0

        # 現在の状態・フラグに応じた反応
        if not self.is_honest:
            w["prof_i"] += 4.0
            w["prof_tsune"] += 3.0
        if self.raised_hand:
            w["prof_hosano"] += 6.0
        if self.has_kakomon:
            w["prof_saga"] += 4.0
            w["prof_ku"] = 0.0
        if self.students <= 8 or self.gpa <= 0.70 or self.money < 3000:
            w["prof_ki"] = 4.0
        else:
            w["prof_ki"] = 0.0

        # 既出の先生はランダム出現率を大きく下げ、多様な先生が出現するようにする
        for p in self.appeared_profs:
            if p in w:
                w[p] *= 0.05

        return w

    def _event_weights(self, route: str) -> Dict[str, float]:
        if route == "study":
            w = {
                "evt_library": 6.0,
                "evt_hand": 6.0,
                "evt_textbook": 5.0 if self.money >= 6000 else 1.0,
                "evt_senpai": 3.0,
                "evt_arbeit": 2.0,
                "evt_nomikai": 1.0,
                "evt_daihen": 1.0,
            }
        elif route == "social":
            w = {
                "evt_nomikai": 6.0,
                "evt_daihen": 5.0,
                "evt_senpai": 4.0,
                "evt_arbeit": 3.0,
                "evt_library": 2.0,
                "evt_hand": 1.0,
                "evt_textbook": 1.0,
            }
        elif route == "money":
            w = {
                "evt_arbeit": 6.0,
                "evt_textbook": 6.0 if self.money >= 6000 else 1.0,
                "evt_senpai": 4.0,
                "evt_library": 3.0,
                "evt_hand": 2.0,
                "evt_nomikai": 1.0,
                "evt_daihen": 2.0,
            }
        else:
            w = {
                "evt_library": 3.0,
                "evt_senpai": 3.0,
                "evt_nomikai": 3.0,
                "evt_arbeit": 3.0,
                "evt_textbook": 3.0 if self.money >= 6000 else 1.0,
                "evt_hand": 3.0,
                "evt_daihen": 2.0,
            }
        if self.money < 6000:
            w["evt_arbeit"] += 3.0
        return w

    def _generate_row(self, target_step: int) -> List[str]:
        """step 1..9 の1段（3レーン）を選択連動ルールで生成する。"""
        if target_step == TOTAL_STEPS:
            return list(PRESENTATION_ROW)

        row: List[Optional[str]] = [None, None, None]

        # 序盤 (Step 1) は3方向の戦略を均等に比較できる初期配置にする
        if target_step == 1:
            e_study = self.rng.choice(["evt_library", "evt_hand"])
            e_other = self.rng.choice(["evt_nomikai", "evt_arbeit", "evt_senpai"])
            p_start = self.rng.choice(["prof_moro", "prof_ue", "prof_i", "prof_ku", "prof_ashi"])
            tiles = [e_study, e_other, p_start]
            self.rng.shuffle(tiles)
            self.appeared_profs.append(p_start)
            return tiles

        # 序盤(Step 2..4)は先生1人+イベント2つ、後半(Step 5..9)は先生2人+イベント1つ
        n_prof = 1 if target_step <= 4 else 2
        route = self.current_route()

        prof_w = self._prof_weights(target_step, route)
        prof_keys = list(prof_w.keys())
        chosen_profs = self._weighted_sample_without_replacement(
            prof_keys, [prof_w[k] for k in prof_keys], n_prof
        )
        for p in chosen_profs:
            if p not in self.appeared_profs:
                self.appeared_profs.append(p)

        # 常○先生は巡回ルールに従い (target_step - 1) % 3 のレーンに配置
        if "prof_tsune" in chosen_profs:
            patrol_lane = (target_step - 1) % N_LANES
            row[patrol_lane] = "prof_tsune"
            chosen_profs.remove("prof_tsune")

        open_lanes = [i for i in range(N_LANES) if row[i] is None]
        self.rng.shuffle(open_lanes)
        for p in chosen_profs:
            row[open_lanes.pop()] = p

        evt_w = self._event_weights(route)
        evt_keys = list(evt_w.keys())
        chosen_events = self._weighted_sample_without_replacement(
            evt_keys, [evt_w[k] for k in evt_keys], len(open_lanes)
        )
        for lane_i, evt in zip(open_lanes, chosen_events):
            row[lane_i] = evt

        return [t for t in row if t is not None]

    def _apply_ripple(self, tile_id: str) -> Optional[str]:
        """t+1 の選択によって見えている次の段 (t+2) のマスを確定的に変化させる。"""
        if not self.visible_rows or self.step_idx >= TOTAL_STEPS - 1:
            return None
        next_row = self.visible_rows[0]

        if tile_id == "evt_library":
            for i, tid in enumerate(next_row):
                if tid in ("evt_nomikai", "evt_daihen"):
                    next_row[i] = "evt_hand"
                    return "図書館効果: 次段のサボり枠が[挙手]へ変化"
            for i, tid in enumerate(next_row):
                if ALL_TILES[tid].kind == "event" and tid not in ("evt_hand", "evt_textbook"):
                    replacement = "evt_textbook" if (self.money >= 6000 and "evt_textbook" not in next_row) else "evt_hand"
                    next_row[i] = replacement
                    name = ALL_TILES[replacement].name
                    return f"図書館効果: 次段に[{name}]が出現"
            return None

        if tile_id == "evt_senpai":
            for i, tid in enumerate(next_row):
                if ALL_TILES[tid].kind == "prof" and tid not in ("prof_moro", "prof_ki"):
                    next_row[i] = "prof_moro"
                    return "先輩コネ: 次段の先生1名が[諸○先生(オンデマ)]へ変化"
            return None

        if tile_id == "evt_nomikai":
            if ALL_TILES[next_row[self.lane]].kind == "event":
                next_row[self.lane] = "prof_i"
                return "飲み会目立ち: 次段の正面に[伊○○先生]が出現"
            for i, tid in enumerate(next_row):
                if ALL_TILES[tid].kind == "event" and tid != "evt_arbeit":
                    next_row[i] = "evt_arbeit"
                    return "出費補充: 次段に[バイト]が出現"
            return None

        if tile_id == "evt_arbeit":
            if self.money >= 6000 and "evt_textbook" not in next_row:
                candidates = [i for i, tid in enumerate(next_row) if ALL_TILES[tid].kind == "event"]
                if candidates:
                    target_i = next((i for i in candidates if i != self.lane), candidates[0])
                    next_row[target_i] = "evt_textbook"
                    return "バイト収入: 次段に[課金教材]が出現"
            return None

        if tile_id == "evt_textbook":
            if "prof_ari" not in next_row:
                if "prof_saga" in next_row:
                    idx = next_row.index("prof_saga")
                    next_row[idx] = "prof_ari"
                    return "教材対策: 次段の傾向変更が[有○先生(テスト)]へ変化"
                for i, tid in enumerate(next_row):
                    if ALL_TILES[tid].kind == "event":
                        next_row[i] = "prof_ari"
                        return "教材学習: 次段に[有○先生(テスト)]が出現"
            return None

        if tile_id == "evt_hand":
            if "prof_hosano" not in next_row:
                evts = [i for i, tid in enumerate(next_row) if ALL_TILES[tid].kind == "event"]
                other_evts = [i for i in evts if i != self.lane]
                if other_evts:
                    next_row[other_evts[0]] = "prof_hosano"
                    return "挙手注目: 次段に[H○san○先生]が出現"
                other_profs = [
                    i for i, tid in enumerate(next_row)
                    if ALL_TILES[tid].kind == "prof" and i != self.lane
                ]
                if other_profs:
                    next_row[other_profs[0]] = "prof_hosano"
                    return "挙手注目: 次段の先生が[H○san○先生]へ変化"
            return None

        if tile_id == "evt_daihen":
            patrol = self.step_idx % N_LANES
            if next_row[patrol] != "prof_tsune":
                next_row[patrol] = "prof_tsune"
                return "代返発覚: 次段の巡回レーンに[常○先生]が出現"
            return None

        if tile_id == "prof_ku":
            if "prof_saga" not in next_row:
                for i, tid in enumerate(next_row):
                    if ALL_TILES[tid].kind == "event":
                        next_row[i] = "prof_saga"
                        return "過去問流出: 次段に[嵯○先生(傾向変更)]が出現"
            return None

        return None

    def observe(self) -> Dict[str, object]:
        """ソルバー・UI用の公開観測情報（t+3 以降は None を返す）。"""
        visible_map: List[Optional[List[str]]] = []
        visible_details: List[List[Dict[str, object]]] = []
        for s in range(self.step_idx + 1, TOTAL_STEPS + 1):
            offset = s - (self.step_idx + 1)
            if offset < len(self.visible_rows):
                row = self.visible_rows[offset]
                visible_map.append(list(row))
                visible_details.append([
                    {
                        "tile_id": tid,
                        "name": ALL_TILES[tid].name,
                        "kind": ALL_TILES[tid].kind,
                        "summary": ALL_TILES[tid].summary,
                        "cost_money": ALL_TILES[tid].cost_money,
                    }
                    for tid in row
                ])
            else:
                visible_map.append(None)
        gpa_stage, gpa_grade = gpa_stage_info(self.gpa)
        return {
            "step": self.step_idx,
            "lane": self.lane,
            "parent_chosen": self.parent_chosen,
            "oyagacha_rank": self.oyagacha_rank,
            "parent_options": [
                {
                    "parent_id": p.parent_id,
                    "label": p.label,
                    "students": p.students,
                    "gpa": p.gpa,
                    "money": p.money,
                    "has_kakomon": p.has_kakomon,
                    "is_honest": p.is_honest,
                    "raised_hand": p.raised_hand,
                    "summary": p.summary,
                }
                for p in PARENTS.values()
            ],
            "gacha_count": self.gacha_count,
            "next_gacha_cost": GACHA_COSTS[self.gacha_count] if self.gacha_count < 10 else None,
            "advance_debt": self.advance_debt,
            "gacha_candidates": [
                {"slot": i, "parent_id": pid, "label": PARENTS[pid].label,
                 "students": PARENTS[pid].students, "gpa": PARENTS[pid].gpa,
                 "money": PARENTS[pid].money, "summary": PARENTS[pid].summary}
                for i, pid in enumerate(self.gacha_candidates)
            ],
            "settlement_money": self.money - self.advance_debt if self.done() else None,
            "students": self.students,
            "gpa": self.gpa,
            "gpa_stage": gpa_stage,
            "gpa_grade": gpa_grade,
            "money": self.money,
            "has_kakomon": self.has_kakomon,
            "is_honest": self.is_honest,
            "raised_hand": self.raised_hand,
            "bonus_total": self.bonus_total,
            "thesis_bonus": self.thesis_bonus,
            "route_study": self.route_study,
            "route_social": self.route_social,
            "route_money": self.route_money,
            "current_route": self.current_route(),
            "last_ripple": self.last_ripple,
            "appeared_profs": list(self.appeared_profs),
            "score": self.score(),
            "done": self.done(),
            "cleared": self.cleared,
            "gameover_reason": self.gameover_reason,
            "ranks": self.ranks() if self.done() else None,
            "last_event": self.last_event,
            "visible_steps": list(self.visible_rows),
            "visible_details": visible_details,
            "future_masked": visible_map,
        }

    def legal_actions(self) -> List[str]:
        if self.done():
            return []
        if not self.parent_chosen:
            if not self.gacha_candidates:
                return ["gacha_draw"]
            choices = [f"choose_{i}" for i in range(len(self.gacha_candidates))]
            return choices + (["gacha_draw"] if self.gacha_count < 10 else [])
        next_row = self.visible_rows[0]
        actions: List[str] = []
        for act_name in ACTIONS:
            next_lane = self.lane + ACTION_DELTA[act_name]
            if not (0 <= next_lane < N_LANES):
                continue
            tile = ALL_TILES[next_row[next_lane]]
            if tile.cost_money > 0 and self.money < tile.cost_money:
                continue
            actions.append(act_name)
        return actions

    def step(self, action: str) -> None:
        if not self.parent_chosen:
            if action == "gacha_draw":
                if self.gacha_count >= 10:
                    raise ValueError("親ガチャは最大10回です")
                cost = GACHA_COSTS[self.gacha_count]
                self.advance_debt += cost
                self.gacha_count += 1
                self.gacha_candidates.append(self.gacha_rng.choice(list(PARENTS)))
                self.history.append(f"親ガチャ {self.gacha_count}回目: {PARENTS[self.gacha_candidates[-1]].label} (前借り +{cost}円 / 累計 {self.advance_debt}円)")
                return
            if not action.startswith("choose_"):
                raise ValueError(f"Invalid gacha action: {action}")
            try:
                slot = int(action[7:])
                parent_id = self.gacha_candidates[slot]
            except (ValueError, IndexError):
                raise ValueError(f"Invalid gacha choice: {action}")
            pspec = PARENTS[parent_id]
            self.parent_chosen = True
            self.oyagacha_rank = pspec.label
            self.students = pspec.students
            self.gpa = pspec.gpa
            self.money = pspec.money
            self.has_kakomon = pspec.has_kakomon
            self.is_honest = pspec.is_honest
            self.raised_hand = pspec.raised_hand
            self.history.append(f"親ガチャ採用 [{pspec.label}] 前借り累計 {self.advance_debt:,}円: {pspec.summary}")
            self.last_event = {
                "step": 0,
                "lane": self.lane,
                "tile_id": pspec.parent_id,
                "name": pspec.label,
                "kind": "parent",
                "note": pspec.summary,
                "delta_students": pspec.students,
                "delta_gpa": pspec.gpa,
                "delta_money": pspec.money,
                "delta_bonus": 0,
            }
            return

        if action not in ACTION_DELTA:
            raise ValueError(f"Invalid action: {action}")
        next_lane = self.lane + ACTION_DELTA[action]
        if not (0 <= next_lane < N_LANES):
            raise ValueError(f"Out-of-bounds action {action} from lane {self.lane}")

        row = self.visible_rows.pop(0)
        tile_id = row[next_lane]
        spec = ALL_TILES[tile_id]
        if spec.cost_money > 0 and self.money < spec.cost_money:
            raise ValueError(f"Insufficient money for {tile_id}")

        prev_students = self.students
        prev_gpa = self.gpa
        prev_money = self.money
        prev_bonus = self.bonus_total

        self.lane = next_lane
        self.step_idx += 1

        if self.step_idx == TOTAL_STEPS:
            self.thesis_bonus = compute_thesis_bonus(
                self.lane, self.students, self.gpa, self.money
            )
            self.cleared = True
            self.visible_rows = []
            msg = f"Step 10 [{spec.name}] 発表ボーナス:{self.thesis_bonus:+d} -> 最終得点 {self.score():.0f}"
            self.history.append(msg)
            self.last_event = {
                "step": self.step_idx,
                "lane": self.lane,
                "tile_id": tile_id,
                "name": spec.name,
                "kind": spec.kind,
                "note": f"発表ボーナス {self.thesis_bonus:+d}",
                "delta_students": 0,
                "delta_gpa": 0.0,
                "delta_money": 0,
                "delta_bonus": self.thesis_bonus,
            }
            return

        note = self._apply_tile(tile_id)
        self.gpa = round(min(MAX_GPA, self.gpa), 2)
        self._update_route(tile_id)

        # ゲームオーバー判定
        if self.students <= 0:
            self.gameover_reason = "孤立退学（人数<=0）"
        elif self.gpa <= 0.0:
            self.gpa = 0.0
            self.gameover_reason = "成績不良・除籍（GPA<=0.0）"
        elif self.money < 0:
            self.gameover_reason = "破産（所持金<0）"

        if self.gameover_reason is not None:
            self.last_ripple = None
            self.history.append(f"Step {self.step_idx} [{spec.name}] {note}")
            self.last_event = {
                "step": self.step_idx,
                "lane": self.lane,
                "tile_id": tile_id,
                "name": spec.name,
                "kind": spec.kind,
                "note": note,
                "delta_students": self.students - prev_students,
                "delta_gpa": round(self.gpa - prev_gpa, 2),
                "delta_money": self.money - prev_money,
                "delta_bonus": self.bonus_total - prev_bonus,
            }
            self.visible_rows = []
            return

        ripple_note = self._apply_ripple(tile_id)
        self.last_ripple = ripple_note
        full_note = f"{note} / {ripple_note}" if ripple_note else note
        self.history.append(f"Step {self.step_idx} [{spec.name}] {full_note}")
        self.last_event = {
            "step": self.step_idx,
            "lane": self.lane,
            "tile_id": tile_id,
            "name": spec.name,
            "kind": spec.kind,
            "note": full_note,
            "delta_students": self.students - prev_students,
            "delta_gpa": round(self.gpa - prev_gpa, 2),
            "delta_money": self.money - prev_money,
            "delta_bonus": self.bonus_total - prev_bonus,
        }

        # 視界2ステップ先（step_idx + 2）を新たに生成して追加
        next_visible_step = self.step_idx + 2
        if next_visible_step <= TOTAL_STEPS:
            self.visible_rows.append(self._generate_row(next_visible_step))

    def _consume_kakomon_or_penalty(self) -> bool:
        if self.has_kakomon:
            self.has_kakomon = False
            return True
        return False

    def _apply_tile(self, tile_id: str) -> str:
        # --- 11タイプの先生 ---
        if tile_id == "prof_katsu":
            if self.students >= 30:
                self.students += 5
                self.bonus_total += 20
                return "人数>=30突破! 人数+5, B+20"
            if self._consume_kakomon_or_penalty():
                return "人数不足を過去問で回避!"
            self.gpa -= 0.3
            self.bonus_total -= 10
            return "当てられた! GPA-0.3, B-10"

        if tile_id == "prof_ashi":
            if self.students <= 15:
                self.gpa += 0.2
                self.bonus_total += 20
                return "少人数突破! GPA+0.2, B+20"
            if self._consume_kakomon_or_penalty():
                return "人数超過を過去問で回避!"
            self.students = max(1, self.students // 2)
            self.bonus_total -= 15
            return "連帯責任! 人数半減, B-15"

        if tile_id == "prof_ue":
            if 15 <= self.students <= 30:
                self.gpa += 0.2
                self.bonus_total += 35
                return "適正人数突破! GPA+0.2, B+35"
            if self._consume_kakomon_or_penalty():
                return "境界外を過去問で回避!"
            self.students -= 8
            self.gpa -= 0.2
            self.bonus_total -= 15
            return "範囲外! 人数-8, GPA-0.2, B-15"

        if tile_id == "prof_ari":
            if self.gpa >= 1.5:
                self.gpa += 0.2
                self.bonus_total += 45
                return "テスト突破! GPA+0.2, B+45"
            if self._consume_kakomon_or_penalty():
                return "テスト苦戦を過去問で回避!"
            self.gpa -= 0.4
            self.bonus_total -= 20
            return "テスト赤点! GPA-0.4, B-20"

        if tile_id == "prof_i":
            if self.is_honest:
                self.gpa += 0.25
                self.bonus_total += 20
                return "態度良好! GPA+0.25, B+20"
            if self._consume_kakomon_or_penalty():
                return "態度不良を過去問で回避!"
            self.gpa -= 0.35
            self.bonus_total -= 20
            return "態度不良! GPA-0.35, B-20"

        if tile_id == "prof_hosano":
            if self.raised_hand:
                self.raised_hand = False
                self.gpa += 0.4
                self.bonus_total += 50
                return "挙手消費で大加点! GPA+0.4, B+50"
            self.bonus_total += 10
            return "通常通過 B+10"

        if tile_id == "prof_tsune":
            if self._consume_kakomon_or_penalty():
                return "巡回出席を過去問で回避!"
            self.students = self.students // 2
            self.gpa -= 0.25
            self.bonus_total -= 20
            return "出席確認に遭遇! 人数半減, GPA-0.25, B-20"

        if tile_id == "prof_ku":
            self.has_kakomon = True
            self.gpa -= 0.15
            self.bonus_total += 15
            return "過去問入手! GPA-0.15, B+15"

        if tile_id == "prof_saga":
            if self.has_kakomon:
                self.has_kakomon = False
                self.gpa -= 0.45
                self.bonus_total -= 30
                return "過去問が裏目に! 過去問消失, GPA-0.45, B-30"
            self.bonus_total += 25
            return "傾向変更を無傷で突破! B+25"

        if tile_id == "prof_moro":
            self.students += 5
            self.gpa += 0.1
            self.bonus_total += 15
            return "オンデマンド化! 人数+5, GPA+0.1, B+15"

        if tile_id == "prof_ki":
            self.students += 8
            self.gpa += 0.25
            self.bonus_total += 30
            self.is_honest = True
            return "救済枠! 人数+8, GPA+0.25, B+30, 真面目=True"

        # --- 行動・イベント ---
        if tile_id == "evt_library":
            self.gpa += 0.3
            self.is_honest = True
            return "GPA+0.3, 真面目=True"

        if tile_id == "evt_senpai":
            if not self.has_kakomon:
                self.has_kakomon = True
                return "過去問を入手!"
            self.gpa += 0.1
            self.money += 2000
            return "過去問所持済: GPA+0.1, +2,000円"

        if tile_id == "evt_nomikai":
            self.students += 12
            self.gpa -= 0.25
            self.money -= 4000
            self.is_honest = False
            return "人数+12, GPA-0.25, -4,000円, 真面目=False"

        if tile_id == "evt_arbeit":
            self.money += 8000
            self.gpa -= 0.15
            self.students -= 2
            return "+8,000円, GPA-0.15, 人数-2"

        if tile_id == "evt_textbook":
            self.money -= 6000
            self.gpa += 0.4
            return "-6,000円, GPA+0.4"

        if tile_id == "evt_hand":
            self.raised_hand = True
            self.gpa += 0.1
            return "挙手=True, GPA+0.1"

        if tile_id == "evt_daihen":
            self.students += 4
            self.money += 2000
            self.is_honest = False
            return "人数+4, +2,000円, 真面目=False"

        raise ValueError(f"Unknown tile_id: {tile_id}")

    def score(self) -> float:
        if self.done() and self.money - self.advance_debt < 0:
            penalty = max(0, -(self.money - self.advance_debt)) // 100
            return float(max(0, (compute_gameover_score(self.step_idx, self.bonus_total)
                                 if self.gameover_reason else compute_clear_score(
                                     self.students, self.gpa, self.bonus_total, self.thesis_bonus)) - penalty))
        if self.gameover_reason is not None:
            return compute_gameover_score(self.step_idx, self.bonus_total)
        if self.cleared:
            return compute_clear_score(
                self.students, self.gpa, self.bonus_total, self.thesis_bonus
            )
        # 途中経過（1〜9ステップ）は暫定スコア
        return float(max(0, round(self.students * self.gpa) + self.bonus_total))

    def done(self) -> bool:
        return self.cleared or self.gameover_reason is not None

    def ranks(self) -> Dict[str, str]:
        settled_money = self.money - self.advance_debt
        if self.gameover_reason is not None:
            result = {
                "students": "留年・退学",
                "gpa": "留年・退学",
                "money": "留年・退学",
                "total": "留年・退学",
            }
            if settled_money < 0: result["money"] = "借金・赤字"
            return result
        result = {
            "students": _rank_from_thresholds(self.students, (45, 30, 18, 10)),
            "gpa": _rank_from_thresholds(self.gpa, (3.0, 2.2, 1.5, 0.8)),
            "money": _rank_from_thresholds(settled_money, (32000, 22000, 14000, 7000)),
            "total": _rank_from_thresholds(self.score(), (320, 240, 170, 110)),
        }
        if settled_money < 0: result["money"] = "借金・赤字"
        return result

    def render(self) -> str:
        lane_names = ("左(0)", "中(1)", "右(2)")
        kakomon_str = "有" if self.has_kakomon else "無"
        honest_str = "真面目" if self.is_honest else "不良"
        hand_str = "挙手" if self.raised_hand else "通常"
        runner = "  ".join(f"[P:{lane_names[i]}]" if i == self.lane else f"  {lane_names[i]}  " for i in range(N_LANES))

        route_label = ROUTE_LABELS[self.current_route()]
        _, gpa_grade = gpa_stage_info(self.gpa)
        lines = [
            "================================================================",
            f" 爆増！単位＆学生軍団ランナー  | {self.oyagacha_rank} | ルート:{route_label}"
            f"(研{self.route_study}/人{self.route_social}/資{self.route_money})",
            f" Step: {self.step_idx}/{TOTAL_STEPS}  現在レーン: {lane_names[self.lane]}  暫定/最終Score: {self.score():.0f}",
            f" 人数:{self.students:>3} | GPA:{self.gpa:>4.2f}/4.00[{gpa_grade}] | お金:{self.money:>6,}円 | ボーナス:{self.bonus_total:+4d} "
            f"| 過去問:{kakomon_str} | 態度:{honest_str} | {hand_str}",
            f" 位置: {runner}",
            "----------------------------------------------------------------",
        ]
        if self.history:
            lines.append(f" 直前: {self.history[-1]}")

        if self.done():
            if self.gameover_reason:
                lines.append(f" 【GAME OVER】{self.gameover_reason} -> 途中スコア {self.score():.0f}")
            else:
                r = self.ranks()
                lines.append(f" 【卒研突破!】最終スコア {self.score():.0f} (発表ボーナス {self.thesis_bonus:+d})")
                lines.append(
                    f" 4軸ランク => 人数:{r['students']} | GPA:{r['gpa']} | お金:{r['money']} | 総合:{r['total']}"
                )
            settled = self.money - self.advance_debt
            lines.append(f" 親ガチャ精算: {self.money:,}円 − 前借り {self.advance_debt:,}円 = 精算後 {settled:,}円")
            lines.append("================================================================")
            return "\n".join(lines)

        if not self.parent_chosen:
            next_cost = f"+{GACHA_COSTS[self.gacha_count]}円" if self.gacha_count < 10 else "上限"
            lines.append(f" 【親ガチャ】回数:{self.gacha_count}/10 / 次回前借り:{next_cost} / 累計:{self.advance_debt:,}円")
            for i, parent_id in enumerate(self.gacha_candidates):
                p = PARENTS[parent_id]
                lines.append(f"  - choose_{i}: {p.label} | {p.summary}")
            lines.append("  - gacha_draw: ガチャを引く")
            lines.append("----------------------------------------------------------------")

        for offset, row in enumerate(self.visible_rows):
            s_num = self.step_idx + 1 + offset
            tag = "次の手" if offset == 0 else "2手先"
            lines.append(f" [Step {s_num:>2} ({tag})]")
            for lane_i, tile_id in enumerate(row):
                spec = ALL_TILES[tile_id]
                reachable = abs(lane_i - self.lane) <= 1 if offset == 0 else True
                mark = "*" if (offset == 0 and reachable) else " "
                blocked = " (資金不足)" if (offset == 0 and spec.cost_money > self.money) else ""
                lines.append(f"  {mark}{lane_names[lane_i]} {spec.name}{blocked}: {spec.summary}")

        if self.step_idx + 3 <= TOTAL_STEPS:
            lines.append(f" [Step {self.step_idx + 3}〜{TOTAL_STEPS}]  [ ??? | ??? | ??? ] (視界外)")

        lines.append("================================================================")
        return "\n".join(lines)
