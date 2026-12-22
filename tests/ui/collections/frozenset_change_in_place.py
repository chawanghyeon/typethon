def main() -> None:
    items: frozenset[int] = frozenset([1, 2, 3])
    items.update([4])
    items.discard(1)
    items.clear()
    print(items.pop())


if __name__ == "__main__":
    main()
