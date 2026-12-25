class Timer:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self) -> "Timer":
        print("start", self.name)
        return self

    def __exit__(self, *args: object) -> None:
        print("stop", self.name, args[0] is None)


def main() -> None:
    with Timer("a") as t:
        print(t.name)


if __name__ == "__main__":
    main()
