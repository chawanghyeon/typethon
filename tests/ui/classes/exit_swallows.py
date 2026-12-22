class Quiet:
    def __init__(self) -> None:
        self.n = 0

    def __enter__(self) -> None:
        print("in")

    def __exit__(self, exc_type: object, exc: object, tb: object) -> bool:
        return True


def main() -> None:
    with Quiet():
        raise ValueError("lost")


if __name__ == "__main__":
    main()
