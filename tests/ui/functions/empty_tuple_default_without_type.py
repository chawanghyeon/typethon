class Sheet:
    def __init__(self):
        self.cells = {"a": "b", "b": "3"}

    def value(self, name, seen=()):
        if name in seen:
            raise ValueError(f"cycle at {name}")
        text = self.cells[name]
        return int(text) if text.isdigit() else self.value(text, seen + (name,))


def fill(value, names=()):
    for n in names:
        value = value.replace(n, "-")
    return value


def main() -> None:
    print(Sheet().value("a"))
    print(fill("abc", ("a", "b")), fill("abc"), fill("abc", ("c",)))


if __name__ == "__main__":
    main()
