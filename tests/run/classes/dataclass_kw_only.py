from dataclasses import dataclass, field


@dataclass(kw_only=True)
class Options:
    name: str
    retries: int = 3
    tags: list[str] = field(default_factory=list)


@dataclass
class Row:
    key: str
    count: int = field(default=1, kw_only=True)
    label: str = "row"
    note: str = field(kw_only=True, default="")


@dataclass(kw_only=True)
class Base:
    ident: int
    tag: str = "t"


@dataclass
class Child(Base):
    name: str = "c"


def describe(o: Options) -> str:
    return f"{o.name}:{o.retries}:{len(o.tags)}"


def label(c: Child) -> str:
    match c:
        case Child("d"):
            return "d child"
        case Child():
            return "other child"


def main() -> None:
    a = Options(name="a")
    b = Options(tags=["x", "y"], name="b", retries=5)
    a.tags.append("new")
    print(a)
    print(b)
    print(a == b, a == Options(name="a", tags=["new"]))
    print(describe(a), describe(b))
    r = Row("k", count=4)
    s = Row("s", "label", note="n")
    print(r)
    print(s)
    print(r == Row("k", "row", count=4))
    c = Child(ident=1)
    d = Child("d", tag="u", ident=2)
    print(c)
    print(d)
    print(label(c), label(d))


if __name__ == "__main__":
    main()
