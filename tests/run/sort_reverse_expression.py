def order(xs: list[int], down: bool) -> list[int]:
    return sorted(xs, reverse=down)


def main() -> None:
    xs = [3, 1, 2]
    down = True
    xs.sort(reverse=down)
    print(xs)
    xs.sort(reverse=not down)
    print(xs)
    print(order(xs, len(xs) > 2))
    words = {"b": 1, "a": 2}
    print(sorted(words, reverse=words["a"] > 1))


if __name__ == "__main__":
    main()
