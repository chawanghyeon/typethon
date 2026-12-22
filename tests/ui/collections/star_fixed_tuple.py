def main() -> None:
    t = (1, "a", 2)
    first, *rest = t
    print(first, rest)


if __name__ == "__main__":
    main()
