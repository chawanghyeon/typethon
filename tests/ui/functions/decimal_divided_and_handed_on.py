from decimal import ROUND_HALF_UP, Decimal


def whole(x):
    return x.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


class Year:
    def __init__(self, months=12, limit=5000):
        self.months = months
        self.limit = whole(Decimal(limit) * months / 12)


def main():
    print(Year().limit, Year(5, 700).limit)


if __name__ == "__main__":
    main()
