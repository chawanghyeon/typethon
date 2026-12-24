from types import GenericAlias


class Sorter:
    __class_getitem__ = classmethod(GenericAlias)

    def __init__(self, names):
        self.names = names

    def first(self):
        return self.names[0]

    def alias(self):
        kind = GenericAlias(list, int)
        return len(self.names)

    @GenericAlias
    def lost(self):
        return self.names


def double(count):
    return count * 2


def main():
    sorter = Sorter(["a", "b"])
    print(sorter.first(), sorter.alias(), double(4))
    print(sorter.lost())
    print(GenericAlias(list, int))


if __name__ == "__main__":
    main()
