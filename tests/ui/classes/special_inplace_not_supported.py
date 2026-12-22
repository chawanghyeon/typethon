class Counter:
    def __init__(self, n: int) -> None:
        self.n = n

    def __iadd__(self, k: int) -> "Counter":
        self.n += k
        return self


def main() -> None:
    c = Counter(1)
    c += 2
    print(c.n)


if __name__ == "__main__":
    main()
