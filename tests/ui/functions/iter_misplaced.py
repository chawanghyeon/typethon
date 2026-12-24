from dataclasses import dataclass


@dataclass
class Card:
    name: str


def stored(xs: list[int]) -> None:
    held = [iter(xs)]
    print(len(held))


def shared(cards: list[Card]) -> None:
    it = iter(cards)
    print(next(it).name)


def again(xs: list[int]) -> None:
    it = iter(xs)
    other = iter(it)
    print(next(other))


def changed(xs: list[int]) -> None:
    ys = xs.copy()
    it = iter(ys)
    print(next(it))
    ys.append(1)
    print(next(it, 0))


def main() -> None:
    stored([1])
    shared([Card("ace")])
    again([1, 2])
    changed([1, 2])


if __name__ == "__main__":
    main()
