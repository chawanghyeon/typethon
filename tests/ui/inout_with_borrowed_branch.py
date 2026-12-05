from typethon import inout


def grow(xs: inout[list[str]], s: str) -> None:
    xs.append("x")


def main() -> None:
    xs = ["a"]
    other = "b"
    grow(xs, xs[0] if len(xs) > 0 else other)


if __name__ == "__main__":
    main()
