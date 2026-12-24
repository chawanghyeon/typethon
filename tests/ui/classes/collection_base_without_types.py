from collections.abc import Iterator, Mapping


class Prices(Mapping):
    def __getitem__(self, key: str) -> int:
        return len(key)

    def __iter__(self) -> Iterator[str]:
        yield "a"

    def __len__(self) -> int:
        return 1


class Codes(Mapping[str]):
    def __len__(self) -> int:
        return 1


def main() -> None:
    print(1)


if __name__ == "__main__":
    main()
