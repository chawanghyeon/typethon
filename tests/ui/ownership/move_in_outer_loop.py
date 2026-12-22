def main() -> None:
    xs = [1]
    n = 0
    while n < 3:
        n += 1
        for i in range(1):
            xs = [i]
        ys = xs
        print([ys])


if __name__ == "__main__":
    main()
