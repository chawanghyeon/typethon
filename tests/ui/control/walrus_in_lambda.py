def main() -> None:
    print(sorted([3, 1], key=lambda x: (y := -x) + y))


if __name__ == "__main__":
    main()
