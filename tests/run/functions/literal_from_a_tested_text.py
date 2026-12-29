from typing import Literal

Unit = Literal["day", "week", "month"]
Level = Literal[1, 2, 3]
UNITS = ("day", "week", "month")


class Rule:
    def __init__(self, unit: Unit, level: Level | None) -> None:
        self.unit: Unit = unit
        self.level: Level | None = level

    def shown(self) -> str:
        return f"{self.unit}:{self.level}"


def by_tests(text: str) -> Unit:
    if text == "day" or text == "week" or text == "month":
        return text
    raise ValueError(text)


def by_steps(text: str) -> Unit:
    if text == "day":
        return text
    if text in ("week", "month"):
        return text
    raise ValueError(text)


def by_match(text: str) -> Unit:
    match text:
        case "day" | "week" | "month":
            return text
        case _:
            raise ValueError(text)


def by_guard(text: str) -> Unit:
    if text not in UNITS:
        raise ValueError(text)
    return text


def level(n: int) -> Level | None:
    return n if n in (1, 2, 3) else None


def short(unit: Unit) -> str:
    if unit in ("day", "week"):
        few: Literal["day", "week"] = unit
        return few[0]
    last: Literal["month"] = unit
    return last.upper()


def main() -> None:
    texts = ["day", "week", "month", "year"]
    for text in texts:
        for read in (by_tests, by_steps, by_match, by_guard):
            try:
                unit = read(text)
                print(Rule(unit, level(len(unit) - 2)).shown(), short(unit))
            except ValueError as e:
                print("no unit", e)
    kinds: list[Unit] = [t for t in texts if t == "day" or t == "week"]
    print(kinds, {t: by_guard(t) for t in kinds})


if __name__ == "__main__":
    main()
