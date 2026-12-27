BASE = 16
ONE, TWO = 1, 2
THREE = 3
FOUR = THREE + ONE
NAMED = {BASE, ONE, TWO, THREE, FOUR}
WRITTEN = {16, 1, 2, 3, 4}


class Codes:
    TOP = 16
    LOW = 1

    def all(self) -> set[int]:
        return {self.TOP, self.LOW, 2, 3, 4}


def named() -> None:
    print(NAMED, WRITTEN)
    print({BASE, ONE, TWO, THREE, FOUR}, {16, 1, 2, 3, 4}, {BASE, 1, 2, 3, 4})
    print({1 << 4, 2 - 1, 2, 3, 4}, frozenset({BASE, ONE, TWO, THREE, FOUR}))
    print(Codes().all(), {Codes.TOP, Codes.LOW, 2, 3, 4})
    print({(BASE, 1), (ONE, 2), (TWO, 3), (3, 4), (4, 5), (5, 6)})
    print({(16, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6)})


def looped() -> None:
    for n in {16, 1, 2, 3, 4}:
        print(n, end=" ")
    for n in {7, 15}:
        print(n, end=" ")
    for n in {BASE, 1, 2, 3, 4}:
        print(n, end=" ")
    for a, b in {(16, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6)}:
        print(a, b, end=" ")
    print()
    print([n for n in {16, 1, 2, 3, 4}], {n: n for n in {40, 9, 10, 11, 12, 13}})
    print([(a, b) for a in {33, 1} for b in {32, 5, 6, 7, 8} if a != b])
    print(list(n for n in {16, 1, 2, 3, 4}), list({16, 1, 2, 3, 4}))
    kept = {16, 1, 2, 3, 4}
    print(kept, [n for n in kept])
    for i, n in enumerate({16, 1, 2, 3, 4}):
        print(i, n, end=" ")
    print()
    for n in {-1, -2, 14, 30, 7}:
        if n == 7:
            break
        print(n, end=" ")
    print()


def main() -> None:
    named()
    looped()


if __name__ == "__main__":
    main()
