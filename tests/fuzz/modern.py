import random
from collections.abc import Callable

from fuzz.aio import ASYNC
from fuzz.core import ASYNC_GUARD, ASYNC_HEADER, HEADER, MODEL_HEADER, Ctx, Scenario
from fuzz.flow import FLOW
from fuzz.owners import OWNERS, WAITING
from fuzz.types import MODELS, TYPES
from fuzz.values import VALUES
from support.native import GUARD

Maker = Callable[[Ctx], Scenario]
SYNC: list[Maker] = [*VALUES, *FLOW, *TYPES, *OWNERS]
AIMED: list[Maker] = [*VALUES, *TYPES[:2]]
ASYNC_SHARE = 0.2
MODEL_SHARE = 0.1
SCENARIOS = 3


class Modern:
    def __init__(self, seed: int, wild: bool = False) -> None:
        self.rng = random.Random(seed)
        self.wild = wild

    def program(self) -> str:
        roll = self.rng.random()
        if roll < ASYNC_SHARE:
            return self.assemble(ASYNC_HEADER, [*ASYNC, *WAITING, *self.sync(1)], True)
        if roll < ASYNC_SHARE + MODEL_SHARE:
            return self.assemble(MODEL_HEADER, MODELS, False)
        return self.assemble(HEADER, self.sync(SCENARIOS), False)

    def sync(self, count: int) -> list[Maker]:
        first = self.rng.choice(AIMED if self.wild else SYNC)
        rest = self.rng.sample([m for m in SYNC if m is not first], count - 1)
        return [first, *rest]

    def assemble(self, header: str, makers: list[Maker], is_async: bool) -> str:
        scenarios = [make(Ctx(self.rng, f"s{i}", self.wild)) for i, make in enumerate(makers, 1)]
        keyword = "async def" if is_async else "def"
        main = f"{keyword} main() -> None:\n" + "".join(f"    {s.call}\n" for s in scenarios)
        return header + "\n\n".join(s.top for s in scenarios) + "\n\n" + main + (ASYNC_GUARD if is_async else GUARD)
