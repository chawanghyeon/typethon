class Item:
    LIMITS = (1, None)

    def limit(self) -> int:
        return self.LIMITS[0]


class Sub(Item):
    pass


def one() -> int:
    return Item().limit()
