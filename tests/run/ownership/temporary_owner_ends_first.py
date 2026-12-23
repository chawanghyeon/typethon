class Bag:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.items: list[str] = [name + str(i) for i in range(3)]
        self.sizes: dict[str, int] = {name: len(name)}

    def __del__(self) -> None:
        print("del", self.name)


def named(name: str) -> str:
    return Bag(name).name


def main() -> None:
    for item in Bag("held").items:
        print(item)
    for key, size in Bag("sized").sizes.items():
        print(key, size)
    print(Bag("shown").name)
    print(len(Bag("counted").items))
    print(Bag("picked").items[1])
    text = Bag("kept").name
    print("then", text)
    items = Bag("listed").items
    print("then", items)
    print(f"{Bag('f').name} {Bag('g').name}")
    print(named("returned"))
    print("end")


if __name__ == "__main__":
    main()
