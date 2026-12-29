from shop.cart import Cart


def main() -> None:
    cart = Cart()
    cart.add("pen", 3)
    print(cart.total, cart.lines[0].name)


if __name__ == "__main__":
    main()
