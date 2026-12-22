def on_the_right_of_and(a: int, b: int) -> None:
    if a > 0 and (n := b) > 0:
        print(a)
    print(n)


def on_the_right_of_or(a: int, b: int) -> None:
    if a > 5 or (m := b) > 5:
        print(m)


def main() -> None:
    on_the_right_of_and(1, 2)
    on_the_right_of_or(1, 2)


if __name__ == "__main__":
    main()
