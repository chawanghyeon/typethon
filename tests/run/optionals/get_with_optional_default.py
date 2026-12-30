class Names:
    def __init__(self) -> None:
        self.held: dict[int, str] = {1: "one"}

    def name_of(self, n: int, default: str | None = None) -> str | None:
        return self.held.get(n, default)


def main() -> None:
    names = Names()
    print(names.name_of(1), names.name_of(2), names.name_of(2, "two"))
    held = {"a": 1.5}
    least: float | None = None
    print(held.get("a", least), held.get("b", least))


if __name__ == "__main__":
    main()
