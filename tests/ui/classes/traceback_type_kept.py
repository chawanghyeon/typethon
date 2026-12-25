from types import TracebackType


def last_line(tb: TracebackType) -> int:
    return tb.tb_lineno


class Section:
    def __enter__(self) -> None:
        print("in")

    def told(self, tb: TracebackType | None) -> bool:
        return tb is None

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, tb: TracebackType | None
    ) -> None:
        print("out")


def main() -> None:
    with Section():
        print(1)


if __name__ == "__main__":
    main()
