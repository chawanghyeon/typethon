def main() -> None:
    a: list[list[int]] = [[1]]
    b: list[list[int]] = [[2]]
    a.extend(b)
    a[1].append(9)
    print(a, b)


if __name__ == "__main__":
    main()
