def main() -> None:
    entry = ("a", [1, 2])
    match entry:
        case (name, values):
            values.append(3)
    print(entry, name)
    word = "kept"
    match word:
        case "other":
            print("other")
        case copied:
            print(copied, word)


if __name__ == "__main__":
    main()
