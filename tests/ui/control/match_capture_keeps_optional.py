def main() -> None:
    x: int | None = None
    match x:
        case 1:
            print("one")
        case v:
            print(v + 1)


if __name__ == "__main__":
    main()

