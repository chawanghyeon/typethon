class Spec:
    def __init__(self, path: str) -> None:
        self.path: str = path
        self.parts: list[str] = self.split("/")

    def split(self, mark: str) -> list[str]:
        return self.path.split(mark)


def main() -> None:
    print(Spec("a/b").parts)


if __name__ == "__main__":
    main()
