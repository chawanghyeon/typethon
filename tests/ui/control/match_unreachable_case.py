def main() -> None:
    n = 3
    match n:
        case 1:
            print("one")
        case _:
            print("other")
        case 2:
            print("two")


if __name__ == "__main__":
    main()

