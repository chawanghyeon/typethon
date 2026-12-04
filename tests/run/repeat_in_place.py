def main() -> None:
    s = "ab"
    s *= 3
    print(s)
    n = [0, 1]
    n *= 3
    print(n)
    n *= 0
    print(n)
    names = ["x"]
    names *= 2
    print(names)


if __name__ == "__main__":
    main()
