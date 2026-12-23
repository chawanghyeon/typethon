class Problem(Exception):
    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.text: str = text


class Holder:
    def __init__(self) -> None:
        self.problem: Problem = Problem("kept")


def main() -> None:
    h = Holder()
    try:
        raise h.problem
    except Problem as e:
        print(e)


if __name__ == "__main__":
    main()
