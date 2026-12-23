from typethon import inout


def counted(name: str, calls: inout[list[str]]) -> dict[str, int]:
    calls.append(name)
    print("called", name)
    return {name: len(calls), name + name: len(calls)}


class Bag:
    def __init__(self, name: str) -> None:
        print("make", name)
        self.name: str = name
        self.sizes: dict[str, int] = {name: len(name)}

    def __del__(self) -> None:
        print("del", self.name)


def main() -> None:
    calls: list[str] = []
    for key, value in counted("a", calls).items():
        print(key, value)
    print({value: key for key, value in counted("b", calls).items()})
    for key, value in sorted(counted("c", calls).items()):
        print(key, value)
    for key, size in Bag("sized").sizes.items():
        print(key, size)
    print(calls)


if __name__ == "__main__":
    main()
