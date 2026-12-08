from dataclasses import dataclass


@dataclass
class Box:
    kids: list[int]
    more: list[int]


def make() -> Box:
    return Box([1, 2], [3])


def main() -> None:
    xs = [0]
    xs += make().kids
    box = make()
    box.kids += make().more
    box.kids += box.more
    box.more += box.more
    print(xs, box)


if __name__ == "__main__":
    main()
