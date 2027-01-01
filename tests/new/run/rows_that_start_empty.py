def lists() -> list[tuple[int, list[int]]]:
    return [(1, [1, 1]), (2, [2])]


def main() -> None:
    d: dict[int, list[int]] = {0: []}
    d.update([(3, [3, 3, 3]), (1, [])])
    print(d)


if __name__ == "__main__":
    main()
