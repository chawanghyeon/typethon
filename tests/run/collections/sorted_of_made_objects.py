class Size:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __lt__(self, other: "Size") -> bool:
        return self.n < other.n

    def __repr__(self) -> str:
        return f"S{self.n}"


def main() -> None:
    print(sorted(Size(n) for n in (3, 1, 2)))
    sizes = sorted((Size(int(text)) for text in "5 9 7".split()), reverse=True)
    sizes[0].n = 1
    print(sizes, [str(s) for s in sorted(Size(n) for n in range(3, 0, -1))])


if __name__ == "__main__":
    main()
