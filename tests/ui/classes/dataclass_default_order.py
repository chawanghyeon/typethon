from dataclasses import dataclass, field


@dataclass
class Late:
    a: int = 1
    b: int = field(kw_only=True)
    c: int


@dataclass
class Factory:
    a: list[int] = field(default_factory=list)
    b: int


@dataclass(kw_only=True)
class Fine:
    a: int = 1
    b: int


def main() -> None:
    print(Late(c=1, b=2), Factory(b=1), Fine(b=1))


if __name__ == "__main__":
    main()
