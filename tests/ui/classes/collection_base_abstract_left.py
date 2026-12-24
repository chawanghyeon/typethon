from collections.abc import MutableSequence


class Names(MutableSequence[str]):
    def __init__(self) -> None:
        self.held: list[str] = []

    def __getitem__(self, index: int) -> str:
        return self.held[index]

    def __len__(self) -> int:
        return len(self.held)


def main() -> None:
    print(len(Names()))


if __name__ == "__main__":
    main()
