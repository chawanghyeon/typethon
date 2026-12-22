def main() -> None:
    items = [4]
    match items:
        case moved:
            print([moved])
    print(items)


if __name__ == "__main__":
    main()
