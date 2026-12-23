from typethon import inout


class Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name
        print("open", name)

    def __del__(self) -> None:
        print("close", self.name)


def scoped() -> None:
    g = Guard("scoped")
    print("in", g.name)


def replaced() -> None:
    g = Guard("first")
    g = Guard("second")
    print("replaced", g.name)


def moved(items: inout[list[Guard]]) -> int:
    items.append(Guard("moved"))
    return len(items)


def main() -> None:
    scoped()
    replaced()
    kept = [Guard("kept")]
    print(moved(kept))
    Guard("temporary")
    print("end")


if __name__ == "__main__":
    main()
