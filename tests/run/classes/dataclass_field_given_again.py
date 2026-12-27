from dataclasses import astuple, dataclass, fields


@dataclass
class Base:
    a: int = 1
    b: int = 2


@dataclass
class Sub(Base):
    c: int = 3
    a: int = 5


@dataclass
class Last(Sub):
    b: int = 7
    d: str = "d"


def main() -> None:
    s = Sub(10, 20, 30)
    print(s, astuple(s), astuple(Sub()), astuple(Last()))
    print([f.name for f in fields(s)], [f.name for f in fields(Last)])
    print(list(Sub.__dataclass_fields__))


if __name__ == "__main__":
    main()
