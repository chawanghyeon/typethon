from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def main() -> None:
    a = User("a", [])
    rows = [a]
    print(a)
    print(rows)


if __name__ == "__main__":
    main()
