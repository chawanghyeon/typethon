class Half:
    def __init__(self) -> None:
        self.n = 0

    def __enter__(self) -> None:
        print("in")


def main() -> None:
    with Half():
        print("body")


if __name__ == "__main__":
    main()
