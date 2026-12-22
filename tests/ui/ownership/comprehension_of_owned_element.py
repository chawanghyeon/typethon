from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def main() -> None:
    a = User("a", ["x"])
    rows = [a.tags for _ in range(2)]
    print(rows)


if __name__ == "__main__":
    main()
