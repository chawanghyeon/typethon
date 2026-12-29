from shop.cart import Cart
from shop.line import Line


def main() -> None:
    line = Line("tea", 3)
    cart = Cart(2)
    print(cart.total(line), line.told(cart), line.asked(cart))


if __name__ == "__main__":
    main()
