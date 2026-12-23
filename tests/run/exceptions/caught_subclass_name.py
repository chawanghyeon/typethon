class Base(Exception):
    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.text: str = text


class Child(Base):
    def __init__(self, text: str, extra: int) -> None:
        super().__init__(text)
        self.extra: int = extra


def main() -> None:
    try:
        raise Child("c", 3)
    except Base as e:
        print(type(e).__name__, e, e.text)
    try:
        raise Child("d", 4)
    except Exception as e:
        print(type(e).__name__, e)


if __name__ == "__main__":
    main()
