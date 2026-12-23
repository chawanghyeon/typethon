import copy


class Loud(Exception):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name: str = name

    def __del__(self) -> None:
        print("del", self.name)


def main() -> None:
    errors: list[Exception] = [Loud("a")]
    others = copy.deepcopy(errors)
    errors.clear()
    print("cleared", len(others), others[0])
    others.clear()
    print("end")


if __name__ == "__main__":
    main()
