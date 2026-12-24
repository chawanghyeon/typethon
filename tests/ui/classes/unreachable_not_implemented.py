class V:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __lt__(self, other: "V") -> bool:
        if isinstance(other, V):
            return self.n < other.n
        return NotImplemented


def main() -> None:
    print(V(1) < V(2))


if __name__ == "__main__":
    main()
