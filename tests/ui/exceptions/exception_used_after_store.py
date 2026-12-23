import copy


class Failure(Exception):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name: str = name

    def __del__(self) -> None:
        print("gone", self.name)


def main() -> None:
    errors: list[Exception] = []
    err = Failure("a")
    errors.append(err)
    print(err.name, len(errors))


if __name__ == "__main__":
    main()
