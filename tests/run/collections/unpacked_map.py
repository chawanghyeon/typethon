def pair(text: str) -> int:
    a, b = map(int, text.split("-", 1))
    return a * b


def hm(text: str) -> tuple[int, int]:
    hour, minute = (int(x) for x in text.split(":"))
    return hour, minute


def main() -> None:
    print(pair("3-4"), hm("09:30"))
    x, *rest = map(str, [1, 2, 3])
    print(x, rest)
    [p, q] = (c.upper() for c in "ab")
    print(p, q)
    for t in ["1", "1:2:3", "a:b"]:
        try:
            print(hm(t))
        except ValueError as e:
            print(e)


if __name__ == "__main__":
    main()
