def main() -> None:
    t = (1, 2)
    match t:
        case (1, x) | (x, 1):
            print(x)
        case _:
            print("no one")


if __name__ == "__main__":
    main()

