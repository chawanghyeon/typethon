class MissingPrice(Exception):
    def __init__(self, name, path):
        super().__init__(f"no price for {name} (in {' > '.join(path)})")
        self.name = name


class Book:
    def __init__(self, recipes):
        self.recipes = recipes

    def cost(self, name, path=()):
        if name not in self.recipes:
            raise MissingPrice(name, path)
        total = 1
        for part in list(self.recipes[name]):
            total += self.cost(part, path + (name,))
        return total


def main():
    book = Book({"cake": ["egg", "icing"], "egg": [], "icing": ["sugar"]})
    print(book.cost("egg"))
    try:
        print(book.cost("cake"))
    except MissingPrice as e:
        print(e, e.name)


if __name__ == "__main__":
    main()
