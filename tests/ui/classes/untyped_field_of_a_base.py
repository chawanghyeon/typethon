class Failure(Exception):
    def __init__(self, text, **details):
        super().__init__(text)
        self.details = details


class Missing(Failure):
    def __init__(self, text, key):
        super().__init__(text, key=key)


class Shape:
    def __init__(self):
        self.name = None


class Square(Shape):
    def __init__(self, name):
        super().__init__()
        self.name = name


def main():
    print(Square("a").name)
    try:
        raise Missing("no", "k")
    except Missing as e:
        print(e)


if __name__ == "__main__":
    main()
