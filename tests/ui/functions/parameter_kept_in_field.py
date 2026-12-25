import json
import os


class Settings:
    def __init__(self, path=None, scale=1.0):
        self.path = path
        self.scale = scale
        self.values = {}

    def load(self):
        if self.path and os.path.exists(self.path):
            with open(self.path) as f:
                self.values.update(json.load(f))

    def scaled(self, n):
        return n * self.scale


class Tree:
    def __init__(self, weight):
        self.weight = weight
        self.children = []

    def total(self):
        return self.weight + sum(c.total() for c in self.children)


def last_error(times):
    last = None
    for i in range(times):
        try:
            raise ValueError(str(i))
        except ValueError as e:
            last = e
    raise last


def main():
    s = Settings()
    s.load()
    print(s.scaled(2), s.values)
    t = Tree(1)
    t.children.append(Tree(2))
    print(t.total())
    try:
        last_error(2)
    except ValueError as e:
        print("caught", e)


if __name__ == "__main__":
    main()
