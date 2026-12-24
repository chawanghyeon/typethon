names = ["first" + str(1)]
made = 0
sizes: dict[str, int] = {}


class Tagged:
    def __init__(self, name: str) -> None:
        global made, names
        made += 1
        self.name: str = name
        self.known: int = len(names)
        self.sizes: dict[str, int] = {key: size for key, size in sizes.items()}
        names.append(name)


class Labelled(Tagged):
    def __init__(self, name: str) -> None:
        super().__init__(name + "!")
        self.first: str = names[0]


holder = Tagged("held")


def main() -> None:
    global sizes
    sizes["a"] = 1
    print(holder.name, holder.known, holder.sizes, made)
    one = Labelled("one")
    print(one.name, one.known, one.sizes, one.first, made, names)


if __name__ == "__main__":
    main()
