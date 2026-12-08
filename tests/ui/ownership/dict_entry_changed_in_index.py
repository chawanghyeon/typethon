from typethon import inout


def wipe(d: inout[dict[int, list[int]]]) -> int:
    del d[3]
    return 0


def main() -> None:
    d = {1: [5, 6], 2: [7], 3: [8]}
    d[3][wipe(d)] = 9
    print(d)


if __name__ == "__main__":
    main()
