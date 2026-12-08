from typethon import inout


def note(log: inout[list[int]], n: int) -> int:
    log.append(n)
    return n


def main() -> None:
    for r in range(-1, 4):
        print(r, 0 <= r < 3, 0 < r <= 2 < 5, r == r == 1)
    log: list[int] = []
    print(1 < note(log, 0) < 5)
    print(0 < note(log, 2) < note(log, 1) < 9)
    print(log)
    print("a" < "b" < "c", "b" < "a" < "c", 0.5 < 1 < 1.5)


if __name__ == "__main__":
    main()
