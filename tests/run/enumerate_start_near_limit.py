def main() -> None:
    for i, x in enumerate(["a", "b"], 9223372036854775806):
        print(i, x)
    for i, c in enumerate("xy", 9223372036854775806):
        print(i, c)


if __name__ == "__main__":
    main()
