def main() -> None:
    a: list[list[int]] = [[3], [1]]
    b = sorted(a)
    b[0].append(9)
    print(a, b)


if __name__ == "__main__":
    main()
