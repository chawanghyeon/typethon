from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def main() -> None:
    table = {"a": User("a", []), "b": User("b", [])}
    rows = list(table.values())[1:]
    table["c"] = User("c", [])
    print(rows)


if __name__ == "__main__":
    main()
