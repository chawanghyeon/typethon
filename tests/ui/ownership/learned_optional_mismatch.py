from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def main() -> None:
    best = None
    best = 1
    best = "two"
    print(best)


if __name__ == "__main__":
    main()
