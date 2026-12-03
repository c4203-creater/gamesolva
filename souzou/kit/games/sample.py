"""例題ゲーム「合体スタック」。

4本の列のどれかにタイルを積む。積んだタイルが真下と同じ数なら合体して +1 になり、
合体は連鎖する。合体するたびに 2**(合体後の数) 点。
どの列にも置けなくなるか、MAX_TURNS 手で終わり。
"""
from api import GameBase

N_COLUMNS = 4
MAX_HEIGHT = 6
MAX_TURNS = 300
TILE_WEIGHTS = {1: 3, 2: 2, 3: 1}


class Game(GameBase):
    def reset(self, seed: int) -> None:
        super().reset(seed)
        self.columns: list[list[int]] = [[] for _ in range(N_COLUMNS)]
        self.points = 0
        self.turn = 0
        self.tile = self._draw()

    def _draw(self) -> int:
        return self.rng.choices(list(TILE_WEIGHTS), weights=list(TILE_WEIGHTS.values()))[0]

    def legal_actions(self) -> list[int]:
        if self.turn >= MAX_TURNS:
            return []
        return [i for i, col in enumerate(self.columns)
                if len(col) < MAX_HEIGHT or col[-1] == self.tile]

    def step(self, action: int) -> None:
        col = self.columns[action]
        col.append(self.tile)
        while len(col) >= 2 and col[-1] == col[-2]:
            v = col.pop() + 1
            col[-1] = v
            self.points += 2 ** v
        self.turn += 1
        self.tile = self._draw()

    def score(self) -> float:
        return self.points

    def done(self) -> bool:
        return not self.legal_actions()

    def render(self) -> str:
        rows = []
        for h in range(MAX_HEIGHT - 1, -1, -1):
            rows.append(" ".join(f"{c[h]:>2}" if h < len(c) else " ." for c in self.columns))
        rows.append(" ".join(f"{i:>2}" for i in range(N_COLUMNS)))
        rows.append(f"次のタイル: {self.tile}  得点: {self.points}  手数: {self.turn}")
        return "\n".join(rows)
