class Failure(Exception):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name: str = name

    def __del__(self) -> None:
        print("gone", self.name)


def main() -> None:
    errors: list[Exception] = []
    try:
        raise Failure("a")
    except Failure as err:
        errors.append(err)
        err.name = "b"
    print(len(errors))


if __name__ == "__main__":
    main()
