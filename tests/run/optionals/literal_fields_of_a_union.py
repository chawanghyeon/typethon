from dataclasses import dataclass
from typing import Literal


@dataclass
class Percent:
    kind: Literal["percent"]
    amount: int


@dataclass
class Fixed:
    kind: Literal["fixed"]
    amount: int


@dataclass
class Free:
    kind: Literal["free"]


def named(rule: Percent | Fixed | Free) -> str:
    return f"{rule.kind}!"


def picked(first: bool) -> Literal["a", "b"]:
    return "a" if first else "b"


def main() -> None:
    rules: list[Percent | Fixed | Free] = [Percent("percent", 3), Fixed("fixed", 4), Free("free")]
    for rule in rules:
        kind = rule.kind
        print(named(rule), kind, rule.kind == "fixed")
    print(picked(True), picked(False))


if __name__ == "__main__":
    main()
