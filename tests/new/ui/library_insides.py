def main() -> None:
    xs = [1]
    xs.reserve(3)
    print(xs.size, b"a".cut(0, 1))

if __name__ == "__main__":
    main()
