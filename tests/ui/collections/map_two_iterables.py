def main() -> None:
    xs = [1, 2, 3]
    print(list(map(lambda a, b: a + b, xs, xs)))


if __name__ == "__main__":
    main()
