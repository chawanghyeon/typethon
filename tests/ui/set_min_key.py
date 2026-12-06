def main() -> None:
    s = {3, 1}
    print(min(s, key=lambda v: -v))


if __name__ == "__main__":
    main()
