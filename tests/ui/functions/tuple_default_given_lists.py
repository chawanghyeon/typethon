class Sheet:
    def __init__(self, names=()):
        self.names = names

    def width(self):
        return len(self.names)


def fill(at, values=()):
    row = [str(at)]
    for v in values:
        row.append(v)
    return row


def put(key, groups=("k",)):
    return [key, *sorted(groups)]


def kept(rows = ()):
    return len(rows)


def loose(rows: list = ()):
    return len(rows)


if __name__ == "__main__":
    print(fill(1, ["a"]), fill(2), put("a", ["x", "y"]), put("c"), kept([[1]]), loose([1]))
    print(Sheet(["a"]).width(), Sheet().width())
