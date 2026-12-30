from dataclasses import dataclass


@dataclass
class Box:
    n: int


def main() -> None:
    pair = (Box(1), Box(2))
    mixed = (1, "a")
    t = (1, 2)
    for i in range(2):
        print(pair[i])
        print(mixed[i])
        print(t[i > 0])
        print(t[i / 1])


if __name__ == "__main__":
    main()
