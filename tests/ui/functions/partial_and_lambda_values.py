import json
from functools import partial


class Hook:
    def __init__(self) -> None:
        self.data: dict[str, int] = {"a": 1}

    def scale(self, x: int, by: int = 2) -> int:
        return x * by

    def go(self) -> None:
        double = lambda x: self.scale(x, by=3)  # noqa: E731
        print(double(2))
        dump = partial(json.dumps, indent=2)
        print(dump(self.data))


def main() -> None:
    Hook().go()


if __name__ == "__main__":
    main()
