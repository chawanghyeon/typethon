def show(n: int) -> None:
    print("n", n)


def handle(cmd: str) -> int:
    base = 10
    actions = {"a": lambda: 1, "b": lambda: base + 2}
    if cmd not in actions:
        return -1
    return actions[cmd]()


def main() -> None:
    print(handle("a"), handle("b"), handle("c"))
    steps = [lambda: show(1), lambda: show(2)]
    for step in steps:
        step()
    f = lambda: "x"  # noqa: E731
    print(f())
    table = {"one": (lambda: 1, "first"), "two": (lambda: 2, "second")}
    for name, (made, text) in table.items():
        print(name, made(), text)


if __name__ == "__main__":
    main()
