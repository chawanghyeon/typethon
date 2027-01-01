def main() -> None:
    last = 0
    squares = ((last := x) * x for x in [1, 2, 3])
    print(list(squares))
    print("last", last)
    own = ((n := x + 1) * n for x in [1, 2])
    print(list(own))


if __name__ == "__main__":
    main()
