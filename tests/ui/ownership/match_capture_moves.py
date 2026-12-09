def main() -> None:
    items = [4]
    match items:
        case moved:
            moved.append(5)
    print(items)


if __name__ == "__main__":
    main()
