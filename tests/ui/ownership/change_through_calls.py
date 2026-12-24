NAMES = ["a", "b"]


def forget(name: str) -> None:
    global NAMES
    if name in NAMES:
        NAMES.remove(name)


def leave(name: str) -> None:
    print("bye", name)
    forget(name)


def visit(name: str) -> None:
    if len(name) == 1:
        leave(name)


def main() -> None:
    for name in NAMES:
        visit(name)
    print(NAMES)


if __name__ == "__main__":
    main()
