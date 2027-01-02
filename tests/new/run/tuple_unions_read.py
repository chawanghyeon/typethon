def size(a: str | tuple[str, int] | tuple[str, int, int, int]) -> int:
    if isinstance(a, str):
        return 0
    print(a[0], a[1], a[:2], a[-1])
    match a:
        case (host, port):
            return port
        case (host, port, flow, scope):
            return scope


def one(a: tuple[str, int] | tuple[str, int, int, int]) -> str:
    return a[0]


def main() -> None:
    print(size("x"), size(("a", 1)), size(("b", 2, 3, 4)), one(("a", 1)))


if __name__ == "__main__":
    main()
