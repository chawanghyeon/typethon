def place(value: str) -> int:
    return value + 1


def run(name: str):
    text = place(name).upper()
    if not text:
        return 1
    return 0


def shown(name: str):
    text = place(name).upper()
    return f"<{text}>"


def maybe(name: str):
    text = place(name).upper()
    if text:
        return 1


def main() -> None:
    print(run("a"), shown("a"), maybe("a"))


if __name__ == "__main__":
    main()
