class Index:
    def __init__(self, names: list[str]) -> None:
        self.names = list(names)
        self.by_sound = {}
        for i, name in enumerate(self.names):
            for code in sound(name).split("/"):
                self.by_sound.setdefault(code, []).append(i)

    def add(self, name: str) -> None:
        self.names.append(name)
        for code in sound(name).split("/"):
            self.by_sound.setdefault(code, []).append(len(self.names) - 1)


def sound(name: str):
    return name.upper()


def main() -> None:
    x = Index(["a", "b"])
    x.add("c")
    print(x.by_sound)


if __name__ == "__main__":
    main()
