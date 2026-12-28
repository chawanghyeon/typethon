def arabic_width(n: int) -> None:
    print("%\u0663d|" % n)


def arabic_precision(x: float) -> None:
    print("%.\u0662f|" % x)


def open_key(values: dict[str, str]) -> None:
    print("%(name(s" % values)


def not_read(name: str) -> None:
    print("hello" % name)


def main() -> None:
    arabic_width(5)
    arabic_precision(1.5)
    open_key({"name": "a"})
    not_read("ann")


if __name__ == "__main__":
    main()
