def main() -> None:
    empty: list[int] = []
    xs = [4, 9, 2]
    print(max(xs, default=0), max(empty, default=-1), min(empty, default=7), min(xs, default=100))
    words = ["kiwi", "fig"]
    none: list[str] = []
    print(max(words, default="none"), min(none, default="none"))
    print(max((x for x in xs if x > 5), default=0), max((x for x in xs if x > 50), default=0))
    print(min({3, 1}, default=0), max([1.5, 0.5], default=0.0), min([x * 1.0 for x in empty], default=-0.5))


if __name__ == "__main__":
    main()
