def nothing() -> None:
    print("x")


def main() -> None:
    out = []
    out.append(nothing())


if __name__ == "__main__":
    main()
