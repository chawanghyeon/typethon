from typethon import borrow


class Parser:
    def __init__(self) -> None:
        self.held: dict[str, int] = {"a": 1, "b": 2}

    def defaults(self) -> borrow[dict[str, int]]:
        return self.held

    def keys(self) -> borrow[dict[str, int]]:
        return self.held

    def values(self) -> list[int]:
        return list(self.held.values())


def main() -> None:
    parser = Parser()
    print([k for k in parser.defaults()], [k for k in parser.keys()], [k for k in parser.values()])
    for i, k in enumerate(parser.defaults()):
        print(i, k)
    for k, w in zip(parser.keys(), parser.values(), strict=True):
        print(k, w)
    for i, k in enumerate(reversed(parser.defaults())):
        print(i, k)
    for i, w in enumerate(reversed(parser.keys().values())):
        print(i, w)
    print(list(parser.defaults()), sorted(parser.keys()), {k: 1 for k in parser.defaults()})
    for k in parser.defaults().keys():
        print(k)
    for k, v in parser.keys().items():
        print(k, v)


if __name__ == "__main__":
    main()
