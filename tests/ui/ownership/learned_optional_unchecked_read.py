from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def main() -> None:
    best = None
    for n in [1, 2]:
        best = n
    print(best + 1)


if __name__ == "__main__":
    main()
