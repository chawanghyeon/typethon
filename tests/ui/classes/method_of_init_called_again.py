class Store:
    def __init__(self, names, extra):
        self.names = names
        self.shown = self.load(extra)

    def load(self, extra):
        return [f"{name}!" for name in self.names] + [extra]

    def refresh(self):
        self.shown = self.load("again")
        print(self.shown)


def main():
    store = Store(["a", "b"], "first")
    print(store.shown)
    store.refresh()


if __name__ == "__main__":
    main()
