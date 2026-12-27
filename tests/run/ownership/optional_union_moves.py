from typethon import inout, own


def checked(n: int) -> int:
    if n > 2:
        raise ValueError(f"too long {n}")
    return n


def keep(value: own[list[str] | dict[str, int] | None], store: inout[list[list[str]]], again: bool) -> str:
    if isinstance(value, list):
        n = len(value)
        store.append(value)
        if again:
            value = {"n": checked(n)}
        else:
            checked(n)
            value = None
    elif isinstance(value, dict):
        value["more"] = checked(len(value))
    return f"{value}"


def items(value: own[list[str] | int | None]) -> list[str]:
    if isinstance(value, list):
        return value
    return [] if value is None else [str(value)]


def named_twice(value: own[list[str] | int | None]) -> str:
    if isinstance(value, list):
        held = value
        held.append("more")
        text = f"{held}"
        return f"{text} {len(value)}"
    return f"{value}"


def main() -> None:
    store: list[list[str]] = []
    for again in (True, False):
        for n in range(1, 5):
            try:
                print(keep(["x" * i for i in range(n)], store, again))
            except ValueError as e:
                print("stopped", e)
    print(keep({"a": 1}, store, True), keep(None, store, True))
    print(store, items(["a", "b"]), items(4), items(None))
    print(named_twice(["a"]), named_twice(5), named_twice(None))


if __name__ == "__main__":
    main()
