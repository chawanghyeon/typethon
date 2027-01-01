class Base:
    def __init__(self, text: str, **details: str) -> None:
        self.text: str = text
        self.details: dict[str, str] = details


class Child(Base):
    def __init__(self, text: str, key: str) -> None:
        super().__init__(text, key=key)


def main() -> None:
    print(Child("no", "k").details)


if __name__ == "__main__":
    main()
