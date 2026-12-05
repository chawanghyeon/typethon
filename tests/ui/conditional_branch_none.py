def main() -> None:
    c = len("a") > 0
    x = None if c else print("z")
    print(x is None)


if __name__ == "__main__":
    main()
