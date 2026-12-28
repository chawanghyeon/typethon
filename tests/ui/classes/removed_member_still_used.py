class Counter:
    def __init__(self, start: int) -> None:
        self.count: int = start

    def __getstate__(self) -> dict[str, int]:
        return {"count": self.count, "version": 2}


class Length:
    unit = "m"

    def __init__(self, size: int) -> None:
        self.size: int = size

    def shown(self) -> str:
        return f"{self.size} {self.unit}"


class Road(Length):
    unit = "km"
    LABEL = f"long ({unit})"
    del unit


class Path(Length):
    word = "path"
    LABEL = f"a {word}"
    del word


def main() -> None:
    print(Counter(4).__getstate__())
    print(Length(1).shown(), Road(2).LABEL, Path(3).LABEL)


if __name__ == "__main__":
    main()
