class Box:
    def __init__(self, n: int) -> None:
        self.n: int = n


def shown(values: dict[str, str | bool | None]) -> None:
    for name, value in values.items():
        if value:
            print(name, value)
        if not value:
            print("empty", name)


def named(value: int | str | None) -> int | str:
    return value or "none"


def pick(value: int | str | list[int]) -> str:
    return "yes" if value and value != 3 else "no"


def main() -> None:
    shown({"a": "", "b": True, "c": None, "d": "x", "e": False})
    print(pick(0), pick(""), pick([]), pick(3), pick("s"), pick([1]))
    print(named(0), named(None), named("a"), named(4), bool(pick("s")))
    b: Box | str | None = Box(1)
    while b:
        b = "" if isinstance(b, str) else "t"
    print(isinstance(b, str))


if __name__ == "__main__":
    main()
