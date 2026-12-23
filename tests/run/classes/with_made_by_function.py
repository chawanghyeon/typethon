class Resource:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self) -> "Resource":
        print("enter", self.name)
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        print("exit", self.name)


def opened(name: str) -> Resource:
    return Resource(name.upper())


def main() -> None:
    with opened("db") as r:
        print("using", r.name)


if __name__ == "__main__":
    main()
