class Step:
    def undo(self, n: int) -> str | None:
        return None


class Switch(Step):
    def undo(self, n: int) -> str:
        return "x" * n


def main() -> None:
    steps = [Switch(), Step()]
    for step in steps:
        print(step.undo(2))


if __name__ == "__main__":
    main()
