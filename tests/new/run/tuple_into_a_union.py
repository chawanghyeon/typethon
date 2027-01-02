def told(x: int | str | tuple[int | str, int | str]) -> str:
    if isinstance(x, tuple):
        a, b = x
        return f"{a}/{b}"
    return str(x)


def main() -> None:
    print(told(("a", 1)), told((1, 2)), told(3))
    pair = ("x", "y")
    print(told(pair))
    found: int | tuple[int, str | None] = (1, None)
    print(found)
    hosts: set[int] | dict[int, str] = {1: "a"}
    print(1 in hosts, 2 in hosts)


if __name__ == "__main__":
    main()
