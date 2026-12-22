from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def main() -> None:
    a = User("a", ["x"])
    rows = [a.tags]
    print(a.tags)
    print(rows)


if __name__ == "__main__":
    main()
