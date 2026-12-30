class DsnError(Exception):
    pass


class Deep(Exception):
    def __init__(self, n: int) -> None:
        super().__init__(f"deep {n}")
        self.n: int = n


def tried(n: int) -> None:
    last: Exception | None = None
    for i in range(n):
        try:
            if i % 2:
                raise Deep(i)
            raise DsnError(f"try {i}")
        except DsnError as e:
            last = e
        except Deep as e:
            last = e
    raise RuntimeError("gave up") from last


def main() -> None:
    for n in range(3):
        try:
            tried(n)
        except RuntimeError as e:
            print(e, repr(e.__cause__))


if __name__ == "__main__":
    main()
