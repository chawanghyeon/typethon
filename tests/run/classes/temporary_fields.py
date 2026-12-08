from dataclasses import dataclass


@dataclass
class Box:
    items: list[str]
    name: str
    pair: tuple[str, int]


def make(tag: str) -> Box:
    return Box([str(tag), tag + "!"], tag * 2, (str(tag), 1))


def main() -> None:
    words = [make("a").name, make("b").name]
    print(words)
    kept = make("c").items
    kept.append("d")
    print(kept)
    label = make("e").pair
    print(label)
    print(make("f").items[1], len(make("g").items))


if __name__ == "__main__":
    main()
