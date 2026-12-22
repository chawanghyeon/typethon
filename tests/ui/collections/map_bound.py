def main() -> None:
    xs = [1, 2, 3]
    doubled = map(lambda v: v * 2, xs)
    print(sum(doubled))


if __name__ == "__main__":
    main()
