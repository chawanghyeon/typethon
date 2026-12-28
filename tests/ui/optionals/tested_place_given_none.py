def greet(name: str) -> str:
    if name is None:
        return "nobody"
    return "hello " + name


def find(names: dict[str, str], key: str) -> str:
    return names.get(key)


class Box:
    def __init__(self) -> None:
        self.limit = 5

    def room(self, used: int) -> str:
        if self.limit is None:
            return "any"
        return str(self.limit - used)


def shown(size: int) -> str:
    if size is None:
        return "no size"
    return str(size)


def main() -> None:
    names = {"a": "Ann"}
    print(greet(names.get("a")))
    print(greet(names.get("b")))
    for key in ["a", "b"]:
        found = find(names, key)
        if found is None:
            print(key, "missing")
        else:
            print(key, found.upper())
    box = Box()
    print(box.room(2))
    box.limit = None
    print(box.room(2))
    print(shown(3))


if __name__ == "__main__":
    main()
