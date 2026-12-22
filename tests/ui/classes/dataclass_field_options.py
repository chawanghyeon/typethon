from dataclasses import dataclass, field


@dataclass
class Hidden:
    x: int = field(default=1, repr=False)


@dataclass
class Both:
    x: list[int] = field(default=[], default_factory=list)


@dataclass
class Positional:
    x: int = field(1)


@dataclass
class Strange:
    x: int = field(default_factory=5)
    y: int = field(default_factory=lambda n: n)
    z: list[int] = field(default_factory=lambda: [i for i in range(3)])


@dataclass
class NotBool:
    x: int = field(kw_only=1)


def main() -> None:
    print(Hidden(), Both(), Positional(), Strange(), NotBool())


if __name__ == "__main__":
    main()
