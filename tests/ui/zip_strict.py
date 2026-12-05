def main() -> None:
    for a, b in zip([1], [2], strict=True):
        print(a, b)


if __name__ == "__main__":
    main()
