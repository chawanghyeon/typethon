# ruff: noqa: RUF005
AUTO_ESCAPE = ("{", "}")
NON_HOST: tuple[str, ...] = ("%", "/") + AUTO_ESCAPE
MORE: tuple[str, ...] = NON_HOST + ("?",) + ("#",) * 2
LETTERS = frozenset("abc")
SAFE: frozenset[str] = frozenset("xyz") | LETTERS
NUMBERS: list[float] = [1.5] + [2.0, 3.0]
MAYBE: list[int | None] = [None] + [1]


def joined(extra: tuple[str, ...]) -> tuple[str, ...]:
    both: tuple[str, ...] = ("<", ">") + extra
    return both


def main() -> None:
    print(NON_HOST, MORE, sorted(SAFE), NUMBERS, MAYBE)
    print(joined(NON_HOST), "%" in NON_HOST, len(MORE))


if __name__ == "__main__":
    main()
