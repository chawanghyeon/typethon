def main() -> None:
    strict = True
    for a, b in zip([1], [2], strict=strict):
        print(a, b)


if __name__ == "__main__":
    main()
