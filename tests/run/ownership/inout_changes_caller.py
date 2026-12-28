from typethon import inout


def add_all(out: inout[str], parts: list[str]) -> None:
    for p in parts:
        out += p


def bump(n: inout[int]) -> None:
    n += 1


def step(a: inout[int], b: inout[int]) -> None:
    a, b = b, a + b


def split(text: str, head: inout[str], count: inout[int]) -> None:
    head, count = text[:2], len(text) + count  # noqa: F841


def main() -> None:
    s = "a"
    add_all(s, ["b", "c"])
    n = 1
    bump(n)
    print(s, n)
    a, b = 0, 1
    for _ in range(6):
        step(a, b)
    split("hello", s, n)
    print(a, b, s, n)


if __name__ == "__main__":
    main()
