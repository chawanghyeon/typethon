def pair(key: str) -> tuple[str, int]:
    return key + "!", len(key)


def pick(name: str | None) -> int:
    if name:
        count = len(name)
    else:
        name, count = pair("default")
        print(name)
    return count


def main() -> None:
    print(pick("ann"))
    print(pick(None))
    print(pick(""))
    found: str | None = None
    width = 0
    found, width = pair("abc")
    print(found, width)


if __name__ == "__main__":
    main()
