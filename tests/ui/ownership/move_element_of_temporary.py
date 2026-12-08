from dataclasses import dataclass


@dataclass
class Box:
    items: list[list[str]]


def make() -> Box:
    return Box([["a"]])


def main() -> None:
    i = 0
    words = [make().items[i + 0]]
    print(words)


if __name__ == "__main__":
    main()
