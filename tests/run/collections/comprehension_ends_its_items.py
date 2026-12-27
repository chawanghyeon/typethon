class Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name
        print("open", name)

    def __del__(self) -> None:
        print("del", self.name)


def made(names: list[str]) -> list[Guard]:
    return [Guard(name) for name in names]


def main() -> None:
    names = [g.name for g in made(["a", "b"])]
    print("names", names)
    total = sum(len(g.name) for g in made(["dd", "eee"]))
    print("total", total)
    long = [g for g in made(["f", "gg"]) if len(g.name) > 1]
    print("long", len(long))
    for start in (1, 2):
        try:
            kept = [Guard(str(12 // i)) for i in range(start, -1, -1)]
            print("kept", len(kept))
        except ZeroDivisionError as err:
            print("caught", err)
        print("next")
    try:
        table = {i: Guard("t" + str(12 // i)) for i in (1, 0)}
        print("table", len(table))
    except ZeroDivisionError:
        print("caught in dict")
    print("end")


if __name__ == "__main__":
    main()
