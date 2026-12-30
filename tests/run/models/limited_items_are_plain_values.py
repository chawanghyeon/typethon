from collections import Counter
from typing import Annotated

from pydantic import BaseModel, Field, PositiveInt, StringConstraints

Code = Annotated[str, StringConstraints(min_length=2, max_length=4, pattern=r"^[A-Z]+$")]


class M(BaseModel):
    xs: list[PositiveInt]
    names: dict[Code, PositiveInt] = {}
    rate: list[Annotated[float, Field(ge=0)]] | None = None


def total(values: list[int]) -> int:
    return sum(values)


def grow(values: list[int]) -> list[int]:
    return [v * 2 for v in values]


def main() -> None:
    m = M(xs=[3, 1, 2], names={"AB": 2}, rate=[0.5, 1.0])
    n = m.xs[0]
    n = n - 10
    ys = m.xs.copy()
    ys.append(0)
    ys += [-1]
    for x in m.xs:
        y = x
        y -= 5
        print(y, end=" ")
    print(n, ys, max(m.xs), sorted(m.xs), total(m.xs), grow(m.xs), Counter(m.xs)[3])
    m.xs.append(-4)
    m.names["x"] = 0
    first = next(iter(m.names))
    first = "lower"
    print(first, m, {k.lower(): v for k, v in m.names.items()})
    if m.rate is not None:
        z = m.rate[0]
        z = 1.5
        print(z, sum(m.rate, 0.0))
    other = M(xs=m.xs[:2], names={k: v for k, v in m.names.items() if v}, rate=m.rate.copy() if m.rate else None)
    print(other == m, other)
    values: list[int] = [] if other.rate else other.xs
    print(values)


if __name__ == "__main__":
    main()
