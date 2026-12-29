def main() -> None:
    counts = {"a": 3, "b": 3}
    print(max(counts.items(), key=lambda pair: (pair[1], pair[0]), default=("-", 0)))
    counts.clear()
    print(max(counts.items(), key=lambda pair: pair[1], default=("-", 0)))
    print(min(counts.items(), key=lambda pair: pair[1], default=("none", -1)))


if __name__ == "__main__":
    main()
