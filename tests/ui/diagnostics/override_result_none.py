class Step:
    def __init__(self, name):
        self.name = name

    def undo(self, shop):
        return None


class Switch(Step):
    def undo(self, shop):
        shop.append(self.name)
        return f"{self.name} is back"


def main():
    steps = [Switch("a"), Step("b")]
    shop = []
    for step in steps:
        line = step.undo(shop)
        if line:
            print(line)
    print(shop)


if __name__ == "__main__":
    main()
