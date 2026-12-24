class Values:
    def __init__(self) -> None:
        self.held: dict[str, int] = {}

    def __repr__(self) -> str:
        return "v"

    def same(self, dict: dict[str, int]) -> bool:
        return self.held == dict


class Parser:
    def parsed(self) -> tuple[Values, list[str]]:
        return Values(), []


def main() -> None:
    options, rest = Parser().parsed()
    print(rest, options)


if __name__ == "__main__":
    main()
