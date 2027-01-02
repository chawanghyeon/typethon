def main() -> None:
    two = (3, 8)
    three = (3, 8, 0)
    print(two < three, two <= three, two > three, two >= three)
    print(three < two, three <= two, three > two, three >= two)
    print((3, 9) < three, (3, 9) >= three, (4,) > three, three < (4,))
    print((1, "a") < (1, "b", 2.5), (1, "b", 2.5) <= (1, "b"))


if __name__ == "__main__":
    main()
