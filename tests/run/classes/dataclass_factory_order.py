from dataclasses import dataclass, field


def said(text: str) -> list[str]:
    print("made", text)
    return [text]


def number(n: int) -> int:
    print("given", n)
    return n


@dataclass
class Row:
    first: list[str] = field(default_factory=lambda: said("first"))
    flag: list[str] = field(default_factory=lambda: said("flag"), kw_only=True)
    n: int = 0
    last: list[str] = field(default_factory=lambda: said("last"))

    def __post_init__(self) -> None:
        print("post", self.n)


@dataclass
class Longer(Row):
    extra: list[str] = field(default_factory=lambda: said("extra"))
    first: list[str] = field(default_factory=lambda: said("own first"))


def main() -> None:
    print(Row(n=number(1)))
    print(Row(last=said("given last"), n=number(2)))
    print(Row(flag=said("given flag")))
    print(Longer(n=number(3)))


if __name__ == "__main__":
    main()
