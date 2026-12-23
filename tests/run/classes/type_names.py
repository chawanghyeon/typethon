class Tagged:
    def __init__(self, size: int) -> None:
        self.tag: str = f"{type(self).__name__}/{size}"
        self.size: int = size


def main() -> None:
    print(Tagged(3).tag, type(Tagged(1)).__name__)


if __name__ == "__main__":
    main()
