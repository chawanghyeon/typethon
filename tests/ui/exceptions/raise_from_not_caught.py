def f(s: str) -> None:
    raise ValueError("a") from KeyError("b")


def g(s: str) -> None:
    err = 3
    raise ValueError("a") from err


def main() -> None:
    f("x")
    g("x")


if __name__ == "__main__":
    main()
