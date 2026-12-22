class Logged:
    def __init__(self) -> None:
        self.n = 0

    def __enter__(self) -> None:
        print("in")

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        print(exc)


def main() -> None:
    with Logged():
        print("body")


if __name__ == "__main__":
    main()
