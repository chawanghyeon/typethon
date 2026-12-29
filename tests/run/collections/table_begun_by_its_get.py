def main() -> None:
    sizes = {}
    spans = {}
    for word, size in [("x", 1.5), ("y", 2.0), ("x", 3.0)]:
        low, high = spans.get(word, (size, size))
        spans[word] = (min(low, size), max(high, size))
        sizes[word] = sizes.get(word, 0) + 1
    print(sizes, spans)


if __name__ == "__main__":
    main()
