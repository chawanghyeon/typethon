class Locale:
    def __init__(self, code, texts=None):
        self.code = code
        self.texts = texts or {}
        self.changed = []

    def put(self, name, value):
        old = self.texts.get(name)
        if old == value:
            return False
        self.texts[name] = value
        self.changed.append((name, old))
        return True


def main() -> None:
    found = Locale("a", {"q": "r"})
    print(found.put("x", "y"), found.put("x", "z"), found.changed)


if __name__ == "__main__":
    main()
