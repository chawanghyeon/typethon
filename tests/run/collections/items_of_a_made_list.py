def pairs() -> list[tuple[str, list[int]]]:
    return [("a", [1])]


def main() -> None:
    print({k: v for k, v in pairs()})
    print([v for k, v in pairs()])
    print([v for v in pairs()])


if __name__ == "__main__":
    main()
