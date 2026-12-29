from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field


@dataclass
class Draft:
    name: str
    lines: list[str] = field(default_factory=list)


@contextmanager
def drafting(name: str) -> Generator[Draft]:
    draft = Draft(name)
    try:
        yield draft
    except KeyError as e:
        print("dropped", e, draft.lines)
    else:
        print("saved", draft.name, draft.lines)
    finally:
        print("end", len(draft.lines))


@contextmanager
def noted(title: str) -> Generator[list[str]]:
    notes: list[str] = []
    yield notes
    print(title, notes)


def early(n: int) -> int:
    for k in range(3):
        with noted(f"early {k}") as notes:
            notes.append(str(n))
            if n == k:
                continue
            if n < k:
                return len(notes)
            if n == 9:
                break
            notes.append("more")
    return -1


def nested() -> int:
    with noted("outer") as a, noted("inner") as b, drafting("both") as d:
        a.append("1")
        b.extend(["2", "3"])
        d.lines += a
        return len(b) + len(d.lines)
    return -1


def main() -> None:
    with drafting("one") as d:
        d.lines.append("x")
        d.lines.append("y")
    with drafting("two") as d:
        d.lines.append("z")
        raise KeyError("lost")
    try:
        with drafting("three") as d:
            d.lines.append("w")
            raise ValueError("through")
    except ValueError as e:
        print("got", e)
    print(early(0), early(1), early(9), early(2))
    print(nested())
    with noted("unused"):
        print("inside")


if __name__ == "__main__":
    main()
