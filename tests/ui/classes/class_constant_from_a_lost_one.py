class Base:
    def __init__(self) -> None:
        self.name: str = "b"


class Child(Base):
    name = "child"
    look = name


def main() -> None:
    print(Child().look)


if __name__ == "__main__":
    main()
