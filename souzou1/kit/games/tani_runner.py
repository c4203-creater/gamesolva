"""『爆増！単位＆学生軍団ランナー ～卒研発表を突破せよ～』

詳細仕様:
- 開始時: 同じseedで先2ステップ(Step 1, Step 2)を見た上で、5種類の「親（初期ビルド）」から1つを選択する。
- 全ランク横並び個性型: SSR〜Nは基礎値の優劣ではなく尖った長所と弱点のトレードオフを持つ。
- ステップ: 0 (スタート, lane=1) から 20 (卒研発表) までの全20移動ターン。
- 行動: 親選択時は 5種類の親ID / 移動時は "left" / "stay" / "right"（レーン端および資金不足の有料マスは選択不可）。
- 視界制限: 観測できるのは先2ステップ (t+1, t+2) のみ。t+3 以降は非公開。
- 選択連動マップ:
  1) 連鎖変化(Ripple): t+1 の選択が、見えている t+2 のマスを確定的に変化させる。
  2) ルート傾向(Route): 行動・先生の選択で研究/人脈/実利ルートが育ち、t+3以降の出現傾向が変化する。
- ゲームオーバー条件: students <= 0 / gpa <= 0.0 / money < 0 のいずれか。
- 20ステップ目: 左(共同=人数重視) / 中(理論=GPA重視) / 右(実装=資金重視)。
"""
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from api import GameBase

TOTAL_STEPS = 20
N_LANES = 3
TURN_EVENT_CHANCE = 0.15
TURN_RANDOM_EVENTS: Tuple[Dict[str, object], ...] = (
    {"event_id": "campus_festival", "name": "学園祭の集客", "students": 3, "money": -600, "summary": "学生+3人・資金-600円"},
    {"event_id": "exam_stress", "name": "試験前の緊張", "gpa": -0.10, "bonus": -5, "summary": "GPA-0.10・ボーナス-5"},
    {"event_id": "scholarship", "name": "臨時奨学金", "money": 1200, "summary": "資金+1,200円"},
    {"event_id": "volunteer", "name": "地域ボランティア", "students": 1, "gpa": 0.05, "money": -300, "summary": "学生+1人・GPA+0.05・資金-300円"},
)
MAX_GPA = 4.0
ACTIONS = ("left", "stay", "right")
ACTION_DELTA = {"left": -1, "stay": 0, "right": 1}
GACHA_COSTS = (0, 30, 70, 120, 180, 250, 330, 420, 520, 630)


def maintenance_cost_for_students(students: int) -> int:
    """学生1人あたり50円として、1ターン分の維持費を返す。"""
    return max(0, students) * 50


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

# 効果は親を選んだ後の各ゲームターン終了時に適用。重複取得は残り5ターンへ更新し、
# 同じ効果を重ねて強化しない。異なる効果が同じ能力値に作用する場合は加算する。
PARENT_LONG_EFFECTS: Dict[str, Dict[str, object]] = {
    "parent_ssr": {"effect_id": "capital_support", "name": "財閥の資金援助", "summary": "毎ターン資金+1,000円", "money": 1000, "duration": 5},
    "parent_sr": {"effect_id": "study_support", "name": "特待生の研究支援", "summary": "毎ターンGPA+0.08", "gpa": 0.08, "duration": 5},
    "parent_youkya": {"effect_id": "social_network", "name": "人脈からの紹介", "summary": "毎ターン学生+2人", "students": 2, "duration": 5},
    "parent_gariben": {"effect_id": "study_habit", "name": "勉強習慣の定着", "summary": "毎ターンGPA+0.05・ボーナス+8", "gpa": 0.05, "bonus": 8, "duration": 5},
    "parent_n": {"effect_id": "saving_habit", "name": "堅実な仕送り", "summary": "毎ターン資金+400円", "money": 400, "duration": 5},
}

# 継続効果が有効なターンに条件マスへ進むと、通常効果とは別に一度だけ加算する。
# 追加量は小さく保ち、親ごとに異なる行動を選ぶ理由を作る。
PARENT_SYNERGY_REWARDS: Dict[str, Dict[str, object]] = {
    "parent_ssr": {
        "trigger_tiles": ("evt_arbeit",),
        "condition": "バイトに行く",
        "reward": {"money": 500},
        "summary": "資金+500円",
    },
    "parent_sr": {
        "trigger_tiles": ("evt_library",),
        "condition": "図書館で自習",
        "reward": {"gpa": 0.03, "bonus": 5},
        "summary": "GPA+0.03・ボーナス+5",
    },
    "parent_youkya": {
        "trigger_tiles": ("evt_senpai",),
        "condition": "先輩と仲良くなる",
        "reward": {"students": 2},
        "summary": "学生+2人",
    },
    "parent_gariben": {
        "trigger_tiles": ("prof_ari",),
        "condition": "有○先生のテストを受ける",
        "reward": {"bonus": 12},
        "summary": "ボーナス+12",
    },
    "parent_n": {
        "trigger_tiles": ("prof_moro",),
        "condition": "諸○先生のオンデマンド講義を受ける",
        "reward": {"money": 500},
        "summary": "資金+500円",
    },
}

COMBO_ACTION_LABELS: Dict[str, str] = {
    "evt_library": "勉強（図書館で自習）",
    "evt_hand": "挙手",
    "evt_senpai": "交流（先輩と仲良くなる）",
    "evt_nomikai": "サークル（飲み会に行く）",
    "evt_arbeit": "アルバイト",
    "evt_textbook": "課金教材",
    "prof_katsu": "勝○先生（大人数）",
    "prof_ashi": "芦○先生（少人数）",
    "prof_ue": "上○先生（境界）",
    "prof_ari": "有○先生（テスト）",
    "prof_i": "伊○○先生（態度）",
    "prof_hosano": "H○san○先生（挙手）",
    "prof_tsune": "常○先生（巡回）",
    "prof_ku": "久○先生（過去問）",
    "prof_saga": "嵯○先生（傾向変更）",
    "prof_moro": "諸○先生（オンデマ）",
    "prof_ki": "木○先生（救済）",
}

ACTION_COMBOS: Dict[str, Dict[str, object]] = {
    "honors": {
        "name": "優等生ルート",
        "actions": ("evt_library", "evt_library", "evt_hand"),
        "reward": {"gpa": 0.12},
        "reward_summary": "GPA+0.12",
    },
    "popular": {
        "name": "人気者ルート",
        "actions": ("evt_senpai", "evt_senpai", "evt_nomikai"),
        "reward": {"students": 4},
        "reward_summary": "学生+4人",
    },
    "fundraising": {
        "name": "資金調達ルート",
        "actions": ("evt_arbeit", "evt_arbeit", "evt_senpai"),
        "reward": {"money": 1500},
        "reward_summary": "資金+1,500円",
    },
    "efficient": {
        "name": "効率重視ルート",
        "actions": ("evt_library", "evt_arbeit", "evt_library"),
        "reward": {"gpa": 0.08, "money": 700},
        "reward_summary": "GPA+0.08・資金+700円",
    },
    "honors_teacher": {
        "name": "優等生・先生",
        "actions": ("evt_library", "prof_ari", "evt_hand"),
        "reward": {"gpa": 0.06, "bonus": 10},
        "reward_summary": "GPA+0.06・ボーナス+10",
    },
    "popular_teacher": {
        "name": "人気者・先生",
        "actions": ("evt_senpai", "prof_moro", "evt_nomikai"),
        "reward": {"students": 2},
        "reward_summary": "学生+2人",
    },
    "fundraising_teacher": {
        "name": "資金調達・先生",
        "actions": ("evt_arbeit", "prof_ue", "evt_arbeit"),
        "reward": {"money": 800},
        "reward_summary": "資金+800円",
    },
    "efficient_teacher": {
        "name": "効率重視・先生",
        "actions": ("evt_hand", "prof_hosano", "evt_library"),
        "reward": {"gpa": 0.04, "money": 300},
        "reward_summary": "GPA+0.04・資金+300円",
    },
}

# 親の継続効果がコンボ完成時に有効なら、該当コンボへ追加強化を加える。
PARENT_COMBO_BOOSTS: Dict[str, Dict[str, object]] = {
    "parent_ssr": {"combo_id": "fundraising", "reward": {"money": 500}, "summary": "資金+500円"},
    "parent_sr": {"combo_id": "honors", "reward": {"gpa": 0.05}, "summary": "GPA+0.05"},
    "parent_youkya": {"combo_id": "popular", "reward": {"students": 2}, "summary": "学生+2人"},
    "parent_gariben": {"combo_id": "honors", "reward": {"bonus": 8}, "summary": "ボーナス+8"},
    "parent_n": {"combo_id": "efficient", "reward": {"money": 300}, "summary": "資金+300円"},
}

# 追加した先生コンボにも既存の親効果を拡張し、元の4コンボ強化はそのまま保つ。
PARENT_EXTRA_COMBO_BOOSTS: Dict[str, Dict[str, object]] = {
    "parent_sr": {"combo_id": "honors_teacher", "reward": {"gpa": 0.03}, "summary": "GPA+0.03"},
    "parent_youkya": {"combo_id": "popular_teacher", "reward": {"students": 1}, "summary": "学生+1人"},
    "parent_ssr": {"combo_id": "fundraising_teacher", "reward": {"money": 300}, "summary": "資金+300円"},
    "parent_n": {"combo_id": "efficient_teacher", "reward": {"money": 200}, "summary": "資金+200円"},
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
        "発表合格: 人数15人以上・GPA1.5以上・精算後資金7,000円以上の3条件中2つ以上。発表点: 人数>=25で+80(未満-30) + 人数×2",
    ),
    "pres_center": TileSpec(
        "pres_center",
        "理論発表(GPA重視)",
        "pres",
        "発表合格: 人数15人以上・GPA1.5以上・精算後資金7,000円以上の3条件中2つ以上。発表点: GPA>=1.5で+80(未満-30) + round(GPA×45)",
    ),
    "pres_right": TileSpec(
        "pres_right",
        "実装発表(資金重視)",
        "pres",
        "発表合格: 人数15人以上・GPA1.5以上・精算後資金7,000円以上の3条件中2つ以上。発表点: お金>=12,000円で+80(未満-30) + お金//200",
    ),
}

ALL_TILES: Dict[str, TileSpec] = {**PROFESSORS, **EVENTS, **PRESENTATIONS}
PRESENTATION_ROW = ["pres_left", "pres_center", "pres_right"]

THESIS_MIN_STUDENTS = 15
THESIS_MIN_GPA = 1.5
THESIS_MIN_SETTLED_MONEY = 7000
THESIS_PASS_BONUS = 80
THESIS_FAIL_PENALTY = -80


def evaluate_thesis_conditions(students: int, gpa: float, settled_money: int) -> Tuple[Dict[str, bool], bool]:
    """3条件中2つ以上を卒研発表の合格基準とする。"""
    conditions = {
        "students": students >= THESIS_MIN_STUDENTS,
        "gpa": gpa >= THESIS_MIN_GPA,
        "money": settled_money >= THESIS_MIN_SETTLED_MONEY,
    }
    return conditions, sum(conditions.values()) >= 2


def compute_thesis_bonus(lane: int, students: int, gpa: float, money: int) -> int:
    """最終ステップ「卒研発表」のボーナス点を計算する。"""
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
        self.event_rng = random.Random((seed ^ 0x2D91B7A3) & 0xFFFFFFFF)
        self.rng = self.course_rng
        self.gacha_count = 0
        self.advance_debt = 0
        self.gacha_candidates: List[str] = []
        self.parent_chosen: bool = False
        self.active_parent_effects: List[Dict[str, object]] = []
        self.oyagacha_rank: str = "未選択"
        self.step_idx: int = 0
        self.lane: int = 1  # 初期位置: 中央 (1)
        self.students: int = 0
        self.gpa: float = 0.0
        self.money: int = 0
        self.maintenance_cost: int = 0
        self.maintenance_paid: int = 0
        self.has_kakomon: bool = False
        self.is_honest: bool = True
        self.raised_hand: bool = False
        self.bonus_total: int = 0
        self.thesis_bonus: int = 0
        self.thesis_passed: Optional[bool] = None
        self.thesis_conditions: Dict[str, bool] = {}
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
        self.pending_events: List[Dict[str, object]] = []
        self.last_turn_random_event: Optional[Dict[str, object]] = None
        self.next_delayed_event_id: int = 1
        self.combo_progress: Dict[str, int] = {combo_id: 0 for combo_id in ACTION_COMBOS}
        self.combo_last_step: Dict[str, int] = {combo_id: -1 for combo_id in ACTION_COMBOS}

        # 視界制限: 先2ステップ (step 1 と step 2) のみ生成して公開
        self.visible_rows: List[List[str]] = [
            self._generate_row(1),
            self._generate_row(2),
        ]

    def clone(self) -> "Game":
        """先読み用コピーではガチャ・イベント乱数の今後の列を隠す。"""
        import random
        clone = super().clone()
        course_seed = (self.seed ^ (0x6C8E9CF5 + self.step_idx + 1)) & 0xFFFFFFFF
        clone.rng = random.Random(course_seed)
        clone.course_rng = clone.rng
        masked_seed = (self.seed ^ (0x2D91B7A3 + self.step_idx + 1)) & 0xFFFFFFFF
        clone.event_rng = random.Random(masked_seed)
        gacha_seed = (self.seed ^ 0x5A17C0DE ^ ((self.gacha_count + 1) * 0x9E3779B1)) & 0xFFFFFFFF
        clone.gacha_rng = random.Random(gacha_seed)
        return clone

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
                "evt_nomikai": 2.0,
                "evt_daihen": 2.0,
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
                "evt_daihen": 1.0,
            }
        else:
            w = {
                "evt_library": 3.0,
                "evt_senpai": 3.0,
                "evt_nomikai": 1.5,
                "evt_arbeit": 3.0,
                "evt_textbook": 3.0 if self.money >= 6000 else 1.0,
                "evt_hand": 3.0,
                "evt_daihen": 1.0,
            }
        if self.money < 6000:
            w["evt_arbeit"] += 3.0
        return w

    def _generate_row(self, target_step: int) -> List[str]:
        """step 1..19 の1段（3レーン）を選択連動ルールで生成する。"""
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

        # 序盤(Step 2..4)は先生1人+イベント2つ、後半(Step 5..19)は先生2人+イベント1つ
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
                    "long_effect": PARENT_LONG_EFFECTS[p.parent_id]["summary"],
                    "long_effect_duration": PARENT_LONG_EFFECTS[p.parent_id]["duration"],
                    "synergy_condition": PARENT_SYNERGY_REWARDS[p.parent_id]["condition"],
                    "synergy_reward": PARENT_SYNERGY_REWARDS[p.parent_id]["summary"],
                    "combo_boost": PARENT_COMBO_BOOSTS[p.parent_id]["summary"],
                }
                for p in PARENTS.values()
            ],
            "gacha_count": self.gacha_count,
            "next_gacha_cost": GACHA_COSTS[self.gacha_count] if self.gacha_count < 10 else None,
            "advance_debt": self.advance_debt,
            "gacha_candidates": [
                {"slot": i, "parent_id": pid, "label": PARENTS[pid].label,
                 "students": PARENTS[pid].students, "gpa": PARENTS[pid].gpa,
                 "money": PARENTS[pid].money, "has_kakomon": PARENTS[pid].has_kakomon,
                 "is_honest": PARENTS[pid].is_honest, "raised_hand": PARENTS[pid].raised_hand,
                 "summary": PARENTS[pid].summary,
                 "long_effect": PARENT_LONG_EFFECTS[pid]["summary"],
                 "long_effect_duration": PARENT_LONG_EFFECTS[pid]["duration"],
                 "synergy_condition": PARENT_SYNERGY_REWARDS[pid]["condition"],
                 "synergy_reward": PARENT_SYNERGY_REWARDS[pid]["summary"],
                 "combo_boost": PARENT_COMBO_BOOSTS[pid]["summary"]}
                for i, pid in enumerate(self.gacha_candidates)
            ],
            "settlement_money": self.money - self.advance_debt if self.done() else None,
            "students": self.students,
            "gpa": self.gpa,
            "gpa_stage": gpa_stage,
            "gpa_grade": gpa_grade,
            "money": self.money,
            "maintenance_cost": self.maintenance_cost,
            "maintenance_paid": self.maintenance_paid,
            "has_kakomon": self.has_kakomon,
            "is_honest": self.is_honest,
            "raised_hand": self.raised_hand,
            "bonus_total": self.bonus_total,
            "thesis_bonus": self.thesis_bonus,
            "thesis_passed": self.thesis_passed,
            "thesis_conditions": dict(self.thesis_conditions),
            "active_parent_effects": [
                {
                    **dict(effect),
                    "synergy_condition": PARENT_SYNERGY_REWARDS[str(effect["parent_id"])]["condition"],
                    "synergy_reward": PARENT_SYNERGY_REWARDS[str(effect["parent_id"])]["summary"],
                }
                for effect in self.active_parent_effects
            ],
            "action_combos": self._combo_observations(),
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
            "pending_events": [dict(event) for event in self.pending_events],
            "last_turn_random_event": dict(self.last_turn_random_event) if self.last_turn_random_event else None,
            "turn_event_chance": TURN_EVENT_CHANCE,
            "turn_random_event_options": [dict(event) for event in TURN_RANDOM_EVENTS],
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
                parent_ids = list(PARENTS)
                parent_weights = [10.0 if pid == "parent_n" else 1.5 if pid in ("parent_youkya", "parent_gariben") else 3.0 if pid == "parent_sr" else 2.0 for pid in parent_ids]
                self.gacha_candidates.append(self.gacha_rng.choices(parent_ids, weights=parent_weights, k=1)[0])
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
            self._activate_parent_effect(parent_id)
            parent_effect = PARENT_LONG_EFFECTS[parent_id]
            effect_summary = f"継続効果: {parent_effect['summary']}（{parent_effect['duration']}ターン）"
            self.history.append(f"親ガチャ採用 [{pspec.label}] 前借り累計 {self.advance_debt:,}円: {pspec.summary} / {effect_summary}")
            self.last_event = {
                "step": 0,
                "lane": self.lane,
                "tile_id": pspec.parent_id,
                "name": pspec.label,
                "kind": "parent",
                "note": f"{pspec.summary} / {effect_summary}",
                "delta_students": pspec.students,
                "delta_gpa": pspec.gpa,
                "delta_money": pspec.money,
                "delta_bonus": 0,
            }
            return

        self.maintenance_cost = 0
        self.maintenance_paid = 0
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
        random_event_note = self._trigger_turn_random_event()

        if self.step_idx == TOTAL_STEPS:
            delayed_notes = self._resolve_due_events()
            delayed_note = " / ".join(delayed_notes)
            if self.gameover_reason is not None:
                self.visible_rows = []
                note = "最終ステップで卒研発表"
                if delayed_note:
                    note += f" / {delayed_note}"
                note += " / ゲームオーバーのため発表得点なし・維持費なし"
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
                return
            long_effect_note = self._apply_parent_long_effects()
            settled_money = self.money - self.advance_debt
            self.thesis_conditions, self.thesis_passed = evaluate_thesis_conditions(
                self.students, self.gpa, settled_money
            )
            lane_bonus = compute_thesis_bonus(
                self.lane, self.students, self.gpa, self.money
            )
            result_adjustment = THESIS_PASS_BONUS if self.thesis_passed else THESIS_FAIL_PENALTY
            self.thesis_bonus = lane_bonus + result_adjustment
            self.cleared = True
            self.visible_rows = []
            passed_count = sum(self.thesis_conditions.values())
            condition_text = (
                f"人数 {self.students}/{THESIS_MIN_STUDENTS}人:{'○' if self.thesis_conditions['students'] else '×'}、"
                f"GPA {self.gpa:.2f}/{THESIS_MIN_GPA:.1f}:{'○' if self.thesis_conditions['gpa'] else '×'}、"
                f"精算後資金 {settled_money:,}/{THESIS_MIN_SETTLED_MONEY:,}円:{'○' if self.thesis_conditions['money'] else '×'}"
            )
            verdict = f"卒研発表{'合格' if self.thesis_passed else '不合格'} ({passed_count}/3条件)"
            msg = f"Step {TOTAL_STEPS} [{spec.name}] {verdict} / {condition_text} / 発表点:{self.thesis_bonus:+d}"
            if random_event_note:
                msg += f" / {random_event_note}"
            if long_effect_note:
                msg += f" / {long_effect_note}"
            if delayed_note:
                msg += f" / {delayed_note}"
            msg += f" / 最終ステップのため維持費なし -> 最終得点 {self.score():.0f}"
            self.history.append(msg)
            final_note = f"{verdict} / {condition_text} / 発表点 {self.thesis_bonus:+d}"
            if random_event_note:
                final_note += f" / {random_event_note}"
            if long_effect_note:
                final_note += f" / {long_effect_note}"
            if delayed_note:
                final_note += f" / {delayed_note}"
            final_note += " / 最終ステップのため維持費なし"
            self.last_event = {
                "step": self.step_idx,
                "lane": self.lane,
                "tile_id": tile_id,
                "name": spec.name,
                "kind": spec.kind,
                "note": final_note,
                "delta_students": self.students - prev_students,
                "delta_gpa": round(self.gpa - prev_gpa, 2),
                "delta_money": self.money - prev_money,
                "delta_bonus": self.bonus_total - prev_bonus + self.thesis_bonus,
            }
            return

        if tile_id in EVENTS:
            max_delay = min(2, TOTAL_STEPS - self.step_idx)
            delay = self.rng.randint(1, max_delay)
            event = {
                "event_id": self.next_delayed_event_id,
                "tile_id": tile_id,
                "name": spec.name,
                "triggered_step": self.step_idx,
                "delay_turns": delay,
                "due_step": self.step_idx + delay,
            }
            self.next_delayed_event_id += 1
            self.pending_events.append(event)
            note = f"{spec.name}発生、効果はStep {event['due_step']}に発動予定（{delay}ターン後）"
        else:
            note = self._apply_tile(tile_id)
        if random_event_note:
            note = f"{random_event_note} / {note}"
        self.gpa = round(min(MAX_GPA, self.gpa), 2)
        self._update_route(tile_id)

        # ゲームオーバー判定
        self._update_gameover_reason()
        combo_note = ""
        if self.gameover_reason is None:
            combo_note = self._advance_action_combos(tile_id)
            if combo_note:
                note = f"{note} / {combo_note}"
        synergy_note = ""
        if self.gameover_reason is None:
            synergy_note = self._apply_parent_synergy_reward(tile_id)
            if synergy_note:
                note = f"{note} / {synergy_note}"

        if self.gameover_reason is not None:
            cancellation_note = self._cancel_pending_events()
            if cancellation_note:
                note = f"{note} / {cancellation_note}"
            upkeep_note = self._collect_maintenance()
            self.last_ripple = None
            full_note = f"{note} / {upkeep_note}"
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
            self.visible_rows = []
            return

        ripple_note = self._apply_ripple(tile_id)
        self.last_ripple = ripple_note
        full_note = f"{note} / {ripple_note}" if ripple_note else note
        delayed_notes = self._resolve_due_events()
        if delayed_notes:
            full_note = f"{full_note} / {' / '.join(delayed_notes)}"
        if self.gameover_reason is not None:
            self.visible_rows = []
            upkeep_note = self._collect_maintenance()
            full_note += f" / {upkeep_note}"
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
            return
        long_effect_note = self._apply_parent_long_effects()
        if long_effect_note:
            full_note = f"{full_note} / {long_effect_note}"
        pending_note = self._pending_events_note()
        if pending_note:
            full_note = f"{full_note} / {pending_note}"
        full_note = f"{full_note} / {self._collect_maintenance()}"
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

    def _update_gameover_reason(self) -> None:
        if self.students <= 0:
            self.gameover_reason = "孤立退学（人数<=0）"
        elif self.gpa <= 0.0:
            self.gpa = 0.0
            self.gameover_reason = "成績不良・除籍（GPA<=0.0）"
        elif self.money < 0:
            self.gameover_reason = "破産（所持金<0）"

    def _pending_events_note(self) -> str:
        if not self.pending_events:
            return ""
        items = [
            f"{event['name']}→Step {event['due_step']}発動予定"
            for event in sorted(self.pending_events, key=lambda item: (item["due_step"], item["event_id"]))
            if event["triggered_step"] < self.step_idx
        ]
        return "未発動イベント: " + "、".join(items) if items else ""

    def _cancel_pending_events(self) -> str:
        count = len(self.pending_events)
        if count == 0:
            return ""
        self.pending_events.clear()
        return f"ゲームオーバーのため未発動イベント{count}件を破棄"

    def _resolve_due_events(self) -> List[str]:
        notes: List[str] = []
        due = sorted(
            (event for event in self.pending_events if event["due_step"] <= self.step_idx),
            key=lambda item: (item["due_step"], item["event_id"]),
        )
        for event in due:
            self.pending_events.remove(event)
            effect_note = self._apply_tile(str(event["tile_id"]))
            self.gpa = round(min(MAX_GPA, self.gpa), 2)
            notes.append(
                f"遅延イベント発動: {event['name']}（Step {event['due_step']}予定）: {effect_note}"
            )
            self._update_gameover_reason()
            if self.gameover_reason is not None:
                cancellation_note = self._cancel_pending_events()
                if cancellation_note:
                    notes.append(cancellation_note)
                break
        return notes

    def _collect_maintenance(self) -> str:
        """そのターン終了時の学生数で維持費を一度だけ徴収する。"""
        cost = maintenance_cost_for_students(self.students)
        paid = min(max(self.money, 0), cost)
        self.maintenance_cost = cost
        self.maintenance_paid = paid
        self.money -= paid
        if paid < cost:
            return f"維持費 {cost}円（資金不足のため {paid}円支払、残高 {self.money}円）"
        return f"維持費 {cost}円徴収"

    def _trigger_turn_random_event(self) -> str:
        """専用乱数器でターン開始イベントを抽選・適用する。"""
        self.last_turn_random_event = None
        if self.event_rng.random() >= TURN_EVENT_CHANCE:
            return ""
        event = self.event_rng.choice(TURN_RANDOM_EVENTS)
        student_delta = int(event.get("students", 0))
        gpa_delta = float(event.get("gpa", 0.0))
        money_delta = int(event.get("money", 0))
        bonus_delta = int(event.get("bonus", 0))
        # ランダムイベント単独で即ゲームオーバーや破産を起こさないよう下限を設ける。
        self.students = max(1, self.students + student_delta)
        self.gpa = round(min(MAX_GPA, max(0.01, self.gpa + gpa_delta)), 2)
        self.money = max(0, self.money + money_delta)
        self.bonus_total += bonus_delta
        self.last_turn_random_event = {
            "step": self.step_idx,
            "event_id": event["event_id"],
            "name": event["name"],
            "effect": event["summary"],
            "delta_students": student_delta,
            "delta_gpa": gpa_delta,
            "delta_money": money_delta,
            "delta_bonus": bonus_delta,
        }
        return f"ランダムイベント: {event['name']}（{event['summary']}）"

    def _activate_parent_effect(self, parent_id: str) -> None:
        """選択した親の継続効果を有効化。同一効果の重複は残り期間を更新する。"""
        spec = PARENT_LONG_EFFECTS[parent_id]
        effect_id = str(spec["effect_id"])
        for active in self.active_parent_effects:
            if active["effect_id"] == effect_id:
                active["remaining_turns"] = int(spec["duration"])
                return
        effect = dict(spec)
        effect["parent_id"] = parent_id
        effect["remaining_turns"] = int(spec["duration"])
        effect["last_synergy_step"] = -1
        self.active_parent_effects.append(effect)

    def _apply_parent_synergy_reward(self, tile_id: str) -> str:
        """有効な親効果の条件を満たしたターンに追加報酬を一度だけ加算する。"""
        notes: List[str] = []
        for effect in self.active_parent_effects:
            parent_id = str(effect["parent_id"])
            synergy = PARENT_SYNERGY_REWARDS[parent_id]
            if (
                int(effect["remaining_turns"]) <= 0
                or int(effect.get("last_synergy_step", -1)) == self.step_idx
                or tile_id not in synergy["trigger_tiles"]
            ):
                continue

            reward = synergy["reward"]
            self.students += int(reward.get("students", 0))
            self.gpa = round(min(MAX_GPA, self.gpa + float(reward.get("gpa", 0.0))), 2)
            self.money += int(reward.get("money", 0))
            self.bonus_total += int(reward.get("bonus", 0))
            effect["last_synergy_step"] = self.step_idx
            notes.append(f"親効果連携報酬（{synergy['condition']}）: {synergy['summary']}")
        return " / ".join(notes)

    def _apply_parent_long_effects(self) -> str:
        """各ターン終了時に全効果を加算適用し、残りターンを1減らす。"""
        notes: List[str] = []
        for effect in list(self.active_parent_effects):
            remaining_before = int(effect["remaining_turns"])
            self.students += int(effect.get("students", 0))
            self.gpa += float(effect.get("gpa", 0.0))
            self.money += int(effect.get("money", 0))
            self.bonus_total += int(effect.get("bonus", 0))
            self.gpa = round(min(MAX_GPA, self.gpa), 2)
            remaining = remaining_before - 1
            effect["remaining_turns"] = remaining
            if remaining <= 0:
                notes.append(f"{effect['name']}適用・期間終了")
                self.active_parent_effects.remove(effect)
            else:
                notes.append(f"{effect['name']}適用・残り{remaining}ターン")
        return " / ".join(notes)

    def _consume_kakomon_or_penalty(self) -> bool:
        if self.has_kakomon:
            self.has_kakomon = False
            return True
        return False

    def _combo_observations(self) -> List[Dict[str, object]]:
        """全コンボの公開手順と現在の進捗を返す。"""
        result: List[Dict[str, object]] = []
        parent_boosts = list(PARENT_COMBO_BOOSTS.items()) + list(PARENT_EXTRA_COMBO_BOOSTS.items())
        for combo_id, combo in ACTION_COMBOS.items():
            actions = tuple(combo["actions"])
            progress = self.combo_progress[combo_id]
            next_action = actions[progress] if progress < len(actions) else None
            result.append({
                "combo_id": combo_id,
                "name": combo["name"],
                "actions": [COMBO_ACTION_LABELS[action] for action in actions],
                "action_ids": list(actions),
                "progress": progress,
                "length": len(actions),
                "next_action": COMBO_ACTION_LABELS[next_action] if next_action else None,
                "reward": combo["reward_summary"],
                "parent_boosts": [
                    {
                        "parent_id": parent_id,
                        "parent_label": PARENTS[parent_id].label,
                        "reward": boost["summary"],
                    }
                    for parent_id, boost in parent_boosts
                    if boost["combo_id"] == combo_id
                ],
            })
        return result

    def _apply_combo_reward(self, combo_id: str) -> str:
        """コンボの基本報酬と有効中の親による強化を別々に加算する。"""
        combo = ACTION_COMBOS[combo_id]
        reward = combo["reward"]
        self.students += int(reward.get("students", 0))
        self.gpa = round(min(MAX_GPA, self.gpa + float(reward.get("gpa", 0.0))), 2)
        self.money += int(reward.get("money", 0))
        self.bonus_total += int(reward.get("bonus", 0))
        notes = [str(combo["reward_summary"])]

        for effect in self.active_parent_effects:
            if int(effect["remaining_turns"]) <= 0:
                continue
            parent_id = str(effect["parent_id"])
            boosts = [PARENT_COMBO_BOOSTS[parent_id]]
            if parent_id in PARENT_EXTRA_COMBO_BOOSTS:
                boosts.append(PARENT_EXTRA_COMBO_BOOSTS[parent_id])
            for boost in boosts:
                if boost["combo_id"] != combo_id:
                    continue
                bonus = boost["reward"]
                self.students += int(bonus.get("students", 0))
                self.gpa = round(min(MAX_GPA, self.gpa + float(bonus.get("gpa", 0.0))), 2)
                self.money += int(bonus.get("money", 0))
                self.bonus_total += int(bonus.get("bonus", 0))
                notes.append(f"親効果強化: {boost['summary']}")
        return " / ".join(notes)

    def _advance_action_combos(self, tile_id: str) -> str:
        """今ターンの選択マスで各コンボを独立して1回だけ進める。"""
        notes: List[str] = []
        for combo_id, combo in ACTION_COMBOS.items():
            if self.combo_last_step[combo_id] == self.step_idx:
                continue
            self.combo_last_step[combo_id] = self.step_idx
            actions = tuple(combo["actions"])
            progress = self.combo_progress[combo_id]
            expected = actions[progress]
            if tile_id == expected:
                progress += 1
                if progress == len(actions):
                    reward_note = self._apply_combo_reward(combo_id)
                    notes.append(f"コンボ完成: {combo['name']} -> {reward_note}")
                    progress = 0
                else:
                    next_label = COMBO_ACTION_LABELS[actions[progress]]
                    notes.append(f"{combo['name']} 進捗 {progress}/{len(actions)}、次: {next_label}")
            elif progress:
                notes.append(f"{combo['name']} 失敗、進捗をリセット")
                progress = 0
            self.combo_progress[combo_id] = progress
        return " / ".join(notes)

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
        # 途中経過（1〜19ステップ）は暫定スコア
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
            # 20ターン化で累積点も増えるため、総合ランクの基準も2倍にする。
            "total": _rank_from_thresholds(self.score(), (640, 480, 340, 220)),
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
            f" 維持費:{self.maintenance_cost}円 (徴収:{self.maintenance_paid}円)",
            f" 位置: {runner}",
            "----------------------------------------------------------------",
        ]
        if self.history:
            lines.append(f" 直前: {self.history[-1]}")
        if self.active_parent_effects:
            effects_text = " / ".join(
                f"{effect['name']}: {effect['summary']}、残り{effect['remaining_turns']}ターン / "
                f"連携条件: {PARENT_SYNERGY_REWARDS[str(effect['parent_id'])]['condition']} -> "
                f"{PARENT_SYNERGY_REWARDS[str(effect['parent_id'])]['summary']}"
                for effect in self.active_parent_effects
            )
            lines.append(f" 継続効果: {effects_text}")
            lines.append(" 効果の重複: 同じ効果は期間更新（重ね掛けなし）、異なる効果は加算")

        if self.done():
            if self.gameover_reason:
                lines.append(f" 【GAME OVER】{self.gameover_reason} -> 途中スコア {self.score():.0f}")
            else:
                r = self.ranks()
                verdict = "卒研合格" if self.thesis_passed else "卒研不合格"
                lines.append(f" 【{verdict}】最終スコア {self.score():.0f} (発表点 {self.thesis_bonus:+d})")
                lines.append(" 合格基準: 人数15人以上・GPA1.5以上・精算後資金7,000円以上の3条件中2つ以上")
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
                effect = PARENT_LONG_EFFECTS[parent_id]
                synergy = PARENT_SYNERGY_REWARDS[parent_id]
                lines.append(
                    f"  - choose_{i}: {p.label} | {p.summary} | "
                    f"継続効果: {effect['summary']} ({effect['duration']}ターン) | "
                    f"連携報酬: {synergy['condition']} -> {synergy['summary']} | "
                    f"コンボ強化: {PARENT_COMBO_BOOSTS[parent_id]['summary']}"
                )
            lines.append("  - gacha_draw: ガチャを引く")
            lines.append("----------------------------------------------------------------")

        lines.append(" 【行動コンボ】順番にマスへ進むと完成。順番違いでそのコンボの進捗をリセット")
        for combo_id, combo in ACTION_COMBOS.items():
            actions = tuple(combo["actions"])
            progress = self.combo_progress[combo_id]
            next_action = COMBO_ACTION_LABELS[actions[progress]] if progress < len(actions) else "完成"
            sequence = " → ".join(COMBO_ACTION_LABELS[action] for action in actions)
            boosts = [
                f"{PARENTS[parent_id].label}:{boost['summary']}"
                for parent_id, boost in PARENT_COMBO_BOOSTS.items()
                if boost["combo_id"] == combo_id
            ]
            lines.append(
                f"  - {combo['name']} [{progress}/{len(actions)}] 次:{next_action} | "
                f"手順:{sequence} | 報酬:{combo['reward_summary']} | 親強化:{' / '.join(boosts)}"
            )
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
