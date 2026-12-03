import copy
import random
from typing import Hashable

Action = Hashable


class GameBase:
    """1人用・スコア制ゲームの共通インタフェース。

    乱数は必ず self.rng を使う。clone() は self.rng を作り直すので、
    ソルバーは clone で先読みしても未来の乱数（次に来るピースなど）を知ることはできない。
    """

    def reset(self, seed: int) -> None:
        self.rng = random.Random(seed)

    def legal_actions(self) -> list[Action]:
        raise NotImplementedError

    def step(self, action: Action) -> None:
        raise NotImplementedError

    def score(self) -> float:
        raise NotImplementedError

    def done(self) -> bool:
        raise NotImplementedError

    def render(self) -> str:
        return repr(self.__dict__)

    def clone(self) -> "GameBase":
        c = copy.deepcopy(self)
        c.rng = random.Random()
        return c
