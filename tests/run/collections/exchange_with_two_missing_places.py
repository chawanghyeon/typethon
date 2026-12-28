from typethon import inout


def keys(d: inout[dict[str, int]], a: str, b: str) -> str:
    try:
        d[a], d[b] = d[b], d[a]
    except KeyError as e:
        return f"missing {e}"
    return "done"


def mixed(d: inout[dict[str, int]], xs: inout[list[int]], key: str, at: int) -> str:
    try:
        d[key], xs[at] = xs[at], d[key]
    except KeyError as e:
        return f"key {e}"
    except IndexError as e:
        return f"index {e}"
    return "done"


def main() -> None:
    d = {"a": 1, "b": 2}
    print(keys(d, "a", "b"), d)
    print(keys(d, "p", "q"), keys(d, "a", "q"), keys(d, "p", "b"), d)
    xs = [7, 8]
    print(mixed(d, xs, "a", 1), d, xs)
    print(mixed(d, xs, "zz", 9), mixed(d, xs, "zz", 0), mixed(d, xs, "a", -3), d, xs)


if __name__ == "__main__":
    main()
