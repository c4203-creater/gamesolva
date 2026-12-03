"""『爆増！単位＆学生軍団ランナー ～卒研発表を突破せよ～』

詳細仕様:
- ステップ: 0 (スタート, lane=1) から 10 (卒研発表) までの全10移動ターン。
- 行動: "left" / "stay" / "right"（レーン端および資金不足の有料マスは選択不可）。
- 視界制限: 観測できるのは先2ステップ (t+1, t+2) のみ。t+3 以降は非公開。
- 親ガチャ: SSR / SR / R(陽キャ) / R(ガリ勉) / N で初期値を決定。
- ゲームオーバー条件: students <= 0 / gpa <= 0.0 / money < 0 のいずれか。
- 10ステップ目: 左(共同=人数重視) / 中(理論=GPA重視) / 右(実装=資金重視)。
"""
from typing import Dict, List, NamedTuple, Optional, Tuple

from api import GameBase

TOTAL_STEPS = 10
N_LANES = 3
ACTIONS = ("left", "stay", "right")
ACTION_DELTA = {"left": -1, "stay": 0, "right": 1}

# 親ガチャ排出確率と初期ステータス（設定辞書）
OYAGACHA_PROBS: Dict[str, float] = {
    "SSR": 0.01,
    "SR": 0.09,
    "R_youkya": 0.15,
    "R_gariben": 0.15,
    "N": 0.60,
}

OYAGACHA_STATS: Dict[str, Tuple[str, int, float, int]] = {
    "SSR": ("SSR", 35, 1.8, 300),
    "SR": ("SR", 20, 1.3, 200),
    "R_youkya": ("R(陽キャ・資金型)", 25, 0.8, 250),
    "R_gariben": ("R(ガリ勉・節約型)", 5, 1.6, 50),
    "N": ("N", 10, 1.0, 100),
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
        "過去問入手(所持済ならGPA+0.1・お金+20)",
    ),
    "evt_nomikai": TileSpec(
        "evt_nomikai",
        "飲み会に行く",
        "event",
        "人数+12・GPA-0.25・お金-40・真面目=False",
    ),
    "evt_arbeit": TileSpec(
        "evt_arbeit",
        "バイトに行く",
        "event",
        "お金+80・GPA-0.15・人数-2",
    ),
    "evt_textbook": TileSpec(
        "evt_textbook",
        "課金教材を買う",
        "event",
        "お金-60・GPA+0.4(所持金60未満は選択不可)",
        cost_money=60,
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
        "人数+4・お金+20・真面目=False",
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
        "お金>=120で+80(未満-30) + お金//2",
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
    base = 80 if money >= 120 else -30
    return base + money // 2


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


class Game(GameBase):
    def reset(self, seed: int) -> None:
        super().reset(seed)
        keys = list(OYAGACHA_PROBS.keys())
        weights = [OYAGACHA_PROBS[k] for k in keys]
        gacha_key = self.rng.choices(keys, weights=weights, k=1)[0]
        label, m, g, c = OYAGACHA_STATS[gacha_key]

        self.oyagacha_rank: str = label
        self.step_idx: int = 0
        self.lane: int = 1  # 初期位置: 中央 (1)
        self.students: int = m
        self.gpa: float = g
        self.money: int = c
        self.has_kakomon: bool = False
        self.is_honest: bool = True
        self.raised_hand: bool = False
        self.bonus_total: int = 0
        self.thesis_bonus: int = 0
        self.gameover_reason: Optional[str] = None
        self.cleared: bool = False
        self.remaining_professors: List[str] = list(PROFESSORS.keys())
        self.history: List[str] = []
        self.last_event: Optional[Dict[str, object]] = None

        # 視界制限: 先2ステップ (step 1 と step 2) のみ生成して公開
        self.visible_rows: List[List[str]] = [
            self._generate_row(1),
            self._generate_row(2),
        ]

    def _generate_row(self, target_step: int) -> List[str]:
        """step 1..9 の1段（3レーン）を生成する。先生は全11種から重複なくランダム出現。"""
        if target_step == TOTAL_STEPS:
            return list(PRESENTATION_ROW)

        row: List[Optional[str]] = [None, None, None]

        # 先生出現数: 0, 1, 2 のいずれか（平均約1.0人 -> 9ステップで9人前後、全員は出ない）
        n_prof = self.rng.choices([0, 1, 2], weights=[15, 65, 20], k=1)[0]
        n_prof = min(n_prof, len(self.remaining_professors))
        chosen_profs = self.rng.sample(self.remaining_professors, n_prof)
        for p in chosen_profs:
            self.remaining_professors.remove(p)

        # 常○先生は巡回ルールに従い (target_step - 1) % 3 のレーンに配置
        if "prof_tsune" in chosen_profs:
            patrol_lane = (target_step - 1) % N_LANES
            row[patrol_lane] = "prof_tsune"
            chosen_profs.remove("prof_tsune")

        open_lanes = [i for i in range(N_LANES) if row[i] is None]
        self.rng.shuffle(open_lanes)
        for p in chosen_profs:
            lane_i = open_lanes.pop()
            row[lane_i] = p

        # 残りの空きレーンに行動・イベントマスを重複なし・課金教材は最大1個で配置
        event_pool = list(EVENTS.keys())
        chosen_events = self.rng.sample(event_pool, len(open_lanes))
        for lane_i, evt in zip(open_lanes, chosen_events):
            row[lane_i] = evt

        return [t for t in row if t is not None]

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
        return {
            "step": self.step_idx,
            "lane": self.lane,
            "oyagacha_rank": self.oyagacha_rank,
            "students": self.students,
            "gpa": self.gpa,
            "money": self.money,
            "has_kakomon": self.has_kakomon,
            "is_honest": self.is_honest,
            "raised_hand": self.raised_hand,
            "bonus_total": self.bonus_total,
            "thesis_bonus": self.thesis_bonus,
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
        self.gpa = round(self.gpa, 2)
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

        # ゲームオーバー判定
        if self.students <= 0:
            self.gameover_reason = "孤立退学（人数<=0）"
            self.visible_rows = []
            return
        if self.gpa <= 0.0:
            self.gameover_reason = "成績不良・除籍（GPA<=0.0）"
            self.visible_rows = []
            return
        if self.money < 0:
            self.gameover_reason = "破産（所持金<0）"
            self.visible_rows = []
            return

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
            self.money += 20
            return "過去問所持済: GPA+0.1, お金+20"

        if tile_id == "evt_nomikai":
            self.students += 12
            self.gpa -= 0.25
            self.money -= 40
            self.is_honest = False
            return "人数+12, GPA-0.25, お金-40, 真面目=False"

        if tile_id == "evt_arbeit":
            self.money += 80
            self.gpa -= 0.15
            self.students -= 2
            return "お金+80, GPA-0.15, 人数-2"

        if tile_id == "evt_textbook":
            self.money -= 60
            self.gpa += 0.4
            return "お金-60, GPA+0.4"

        if tile_id == "evt_hand":
            self.raised_hand = True
            self.gpa += 0.1
            return "挙手=True, GPA+0.1"

        if tile_id == "evt_daihen":
            self.students += 4
            self.money += 20
            self.is_honest = False
            return "人数+4, お金+20, 真面目=False"

        raise ValueError(f"Unknown tile_id: {tile_id}")

    def score(self) -> float:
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
        if self.gameover_reason is not None:
            return {
                "students": "留年・退学",
                "gpa": "留年・退学",
                "money": "留年・退学",
                "total": "留年・退学",
            }
        return {
            "students": _rank_from_thresholds(self.students, (45, 30, 18, 10)),
            "gpa": _rank_from_thresholds(self.gpa, (2.6, 2.0, 1.5, 1.0)),
            "money": _rank_from_thresholds(self.money, (320, 220, 140, 70)),
            "total": _rank_from_thresholds(self.score(), (320, 240, 170, 110)),
        }

    def render(self) -> str:
        lane_names = ("左(0)", "中(1)", "右(2)")
        kakomon_str = "有" if self.has_kakomon else "無"
        honest_str = "真面目" if self.is_honest else "不良"
        hand_str = "挙手" if self.raised_hand else "通常"
        runner = "  ".join(f"[P:{lane_names[i]}]" if i == self.lane else f"  {lane_names[i]}  " for i in range(N_LANES))

        lines = [
            "================================================================",
            f" 爆増！単位＆学生軍団ランナー  | 親ガチャ: {self.oyagacha_rank}",
            f" Step: {self.step_idx}/{TOTAL_STEPS}  現在レーン: {lane_names[self.lane]}  暫定/最終Score: {self.score():.0f}",
            f" 人数:{self.students:>3} | GPA:{self.gpa:>4.2f} | お金:{self.money:>4} | ボーナス:{self.bonus_total:+4d} "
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
            lines.append("================================================================")
            return "\n".join(lines)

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
