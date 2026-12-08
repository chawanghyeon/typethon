from typethon import inout


def add_all(out: inout[str], parts: list[str]) -> None:
    for p in parts:
        out += p


def bump(n: inout[int]) -> None:
    n += 1


def main() -> None:
    s = "a"
    add_all(s, ["b", "c"])
    n = 1
    bump(n)
    print(s, n)


if __name__ == "__main__":
    main()
