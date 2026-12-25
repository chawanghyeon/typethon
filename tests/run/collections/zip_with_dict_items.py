def main() -> None:
    d = {"a": 1}
    for i, kv in zip([1, 2], d.items(), strict=False):
        print(i, kv)


if __name__ == "__main__":
    main()
