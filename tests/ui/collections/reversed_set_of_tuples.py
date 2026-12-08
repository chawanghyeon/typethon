def main() -> None:
    s = {(1, 2), (3, 4)}
    for a, b in reversed(s):
        print(a, b)


if __name__ == "__main__":
    main()
