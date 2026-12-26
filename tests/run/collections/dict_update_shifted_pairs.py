def rest(first: bool) -> list[tuple[str, list[int]]]:
    pairs = [(str(i), [i]) for i in range(10)]
    pairs.pop(0)
    if first:
        pairs.insert(0, ("new", [99]))
    return pairs


def main() -> None:
    d: dict[str, list[int]] = {}
    d.update(rest(False))
    d.update(rest(True))
    print(d)


if __name__ == "__main__":
    main()
