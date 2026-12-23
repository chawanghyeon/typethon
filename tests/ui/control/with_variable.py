class Guard:
    def __init__(self) -> None:
        self.n: int = 0

    def __enter__(self) -> None:
        print("in")

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        print("out")


def main() -> None:
    g = Guard()
    with g:
        print("body")


if __name__ == "__main__":
    main()
