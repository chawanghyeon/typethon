import logging


def priced(name: str, price) -> str:
    return "%s costs %s" % (name, price)


def tagged(price) -> str:
    return "<{}> <{price}>".format(price, price=price)


def keyed(price) -> str:
    return "%(price)s of %(name)s" % {"price": price, "name": "tea"}


def alone(price) -> str:
    return "%s!" % price


def rounded(price) -> str:
    return "%.2f and {:.1f}".format(price) % price


def noted(price) -> None:
    logging.warning("price %s", price)


def main() -> None:
    logging.basicConfig(format="%(message)s")
    print(priced("tea", 3), priced("cake", 2.5))
    print(tagged(7), tagged(7.25))
    print(keyed(1), keyed(1.5), alone(2), alone(2.5))
    print(rounded(3), rounded(2.5))
    noted(4)
    noted(4.5)


if __name__ == "__main__":
    main()
