def main() -> None:
    xs = [1]
    for n in range(3):
        for i in range(n):
            xs = [i]
        ys = xs
        print([ys])


if __name__ == "__main__":
    main()
