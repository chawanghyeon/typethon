from dataclasses import dataclass, field


@dataclass
class Shelf:
    name: str = "shelf"
    books: list[str] = field(default_factory=list)


def bad_names(given: dict[str, int]) -> list[str]:
    bad = list()
    for name, count in given.items():
        if count < 0:
            bad.append(name)
    return bad


def grouped(rows: list[tuple[str, str]]) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = dict()
    for group, name in rows:
        inner = out.setdefault(group, dict())
        inner[name] = group
    return out


def parts(text: str) -> list[str]:
    return text.split(",") if text else list()


def main() -> None:
    print(bad_names({"a": -1, "b": 2}))
    print(grouped([("x", "one"), ("x", "two"), ("y", "three")]))
    print(parts("a,b"), parts(""))
    shelf = Shelf()
    shelf.books.append("first")
    print(shelf)


if __name__ == "__main__":
    main()
