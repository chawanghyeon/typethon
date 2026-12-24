def shared() -> None:
    lists = {"k": [1, 2]}
    copied = dict(lists)
    print(copied, lists, {**lists})


def main() -> None:
    shared()


if __name__ == "__main__":
    main()
