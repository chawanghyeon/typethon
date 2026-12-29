from collections.abc import MutableSequence


class Items(MutableSequence[str]):
    def __init__(self, sample: str, rows: list[str] | None = None) -> None:
        self._sample = sample
        self._rows = rows
        self._count = 0

    def _load(self) -> None:
        self._count += 1

    def __getitem__(self, index: int | slice) -> str | list[str]:
        return self._rows[index]

    def __len__(self) -> int:
        return len(self._rows or [])


class Plain:
    def __init__(self, sample: str) -> None:
        self._sample = sample
        self._count = 0

    def fill(self) -> None:
        self._count += 1

    def __getitem__(self, index: int | slice) -> str | list[str]:
        return self._sample[index]


def main() -> None:
    Plain("a").fill()


if __name__ == "__main__":
    main()
