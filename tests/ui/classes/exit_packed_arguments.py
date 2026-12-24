class Timer:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self) -> "Timer":
        print("start", self.name)
        return self

    def __exit__(self, *args) -> None:
        print("stop", self.name)


class Scope:
    def __init__(self) -> None:
        self.depth: int = 0

    def __enter__(self) -> "Scope":
        print("in", self.depth)
        return self

    def __exit__(self, exc_type: object, *rest: object) -> None:
        print("failed" if exc_type is not None else "left")


class Plain:
    def __init__(self) -> None:
        self.open: bool = True

    def __enter__(self) -> "Plain":
        print(self.open)
        return self

    def __exit__(self, kind, value, trace) -> None:
        print("closed", kind is None)


def main() -> None:
    with Timer("a") as t:
        print(t.name)
    with Scope() as s:
        print(s.depth)
    with Plain() as p:
        print(p.open)


if __name__ == "__main__":
    main()
