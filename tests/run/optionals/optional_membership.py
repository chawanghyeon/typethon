from dataclasses import dataclass

from typethon import inout


@dataclass
class Row:
    kind: str | None
    size: int | None


def found(asked: inout[list[str]], name: str) -> str | None:
    asked.append(name)
    return name if name != "z" else None


def main() -> None:
    names = ["a", "b"]
    sizes = {1: "one", 3: "three"}
    for row in [Row("a", 1), Row(None, None), Row("c", 3)]:
        print(row.kind in names, row.kind not in names, row.kind in ("a", "c"), row.kind in {"c", "d"})
        print(row.size in sizes, row.size not in (1, 2), row.size in sizes or row.kind in names)
        if row.size in sizes:
            print(sizes[1])
        try:
            with open("/no/such/file") as f:
                print(f.read())
        except OSError as err:
            print(err.errno in (1, 2), err.errno not in [2, 3])
    asked: list[str] = []
    print(found(asked, "a") in ["a", "c"], found(asked, "z") not in ["a", "c"], found(asked, "b") in {"a": 1}, asked)


if __name__ == "__main__":
    main()
