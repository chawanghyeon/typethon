from collections.abc import Iterator, Mapping


class Prices(Mapping[str, int]):
    def __getitem__(self, key: str) -> int:
        return len(key)

    def __iter__(self) -> Iterator[str]:
        yield "a"

    def __len__(self) -> int:
        return 1


def total(prices: Mapping[str, int]) -> int:
    return sum([price for price in prices.values()])


def main() -> None:
    print(total(Prices()))


if __name__ == "__main__":
    main()
