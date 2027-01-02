class Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("del", self.name)


def made(names: list[str]) -> list[Guard]:
    return [Guard(name) for name in names]


def main() -> None:
    names = [g.name for g in made(["a"])]
    print("names", names)
    table = {g.name: 1 for g in made(["b"])}
    print("table", table)
    for g in made(["c"]):
        print("loop", g.name)
    print("after loop")
    print(len([g.name for g in made(["d"])]))
    print("after print")
    print(any(g.name == "e" for g in made(["e"])))
    print("after any")


if __name__ == "__main__":
    main()
