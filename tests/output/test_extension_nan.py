from pathlib import Path

from support.native import both

NAN = """from dataclasses import dataclass


@dataclass(frozen=True)
class Reading:
    name: str
    value: float
    more: tuple[float, ...] = ()


def missing(name: str) -> Reading:
    return Reading(name, float("nan"))


def main() -> None:
    print(missing("a"), Reading("b", 1.5) == Reading("b", 1.5))


if __name__ == "__main__":
    main()
"""
NAN_CALLER = """import mod

nan = float("nan")
for one in (mod.Reading("a", nan), mod.Reading("b", 1.0, (2.0, nan)), mod.missing("c")):
    before = hash(one)
    kept = [k * 1.5 for k in range(200)]
    print(before == hash(one), len(kept))
    seen = {one: "found"}
    more = [k * 2.5 for k in range(200)]
    print(seen.get(one, "lost"), one in seen, one in {one}, one in [one], len(more), len({one, one}))
print(hash(mod.Reading("b", 1.0)) == hash(mod.Reading("b", 1)))
mod.main()
"""


def test_a_frozen_object_that_holds_nan_keeps_its_hash(tmp_path: Path) -> None:
    got, want = both(tmp_path, NAN, NAN_CALLER)
    assert got == want
