import copy
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass
class P:
    n: int


def spread(xs: Sequence[P]) -> list[P]:
    return [*copy.deepcopy(xs), P(0)]


def held(xs: tuple[P, ...]) -> list[P]:
    out = [*copy.deepcopy(xs)]
    for p in copy.deepcopy(xs):
        if p.n == 2:
            break
        out.append(p)
    return out


def main() -> None:
    pair: tuple[P, ...] = (P(1), P(2), P(3))
    several = [P(4)]
    print(spread(pair), spread(several), held(pair), held(()))
    several[0].n = 9
    print(pair, several)


if __name__ == "__main__":
    main()
