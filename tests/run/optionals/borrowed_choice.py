def show(name: str | None, items: list[int] | None) -> None:
    print(name, items)


def pick(name: str, items: list[int], given: bool) -> None:
    show(name if given else None, items if given else None)
    show(None if given else name, None if given else items)
    print(name if given else None)


def main() -> None:
    pick("ann", [1, 2], True)
    pick("bob", [3], False)


if __name__ == "__main__":
    main()
