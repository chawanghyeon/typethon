def main() -> None:
    a = b = 0
    a += 1
    print(a, b)
    first = last = "x"
    last += "y"
    print(first, last)
    lo = hi = (1, "p")
    print(lo == hi, lo)
    xs = [0, 0, 0]
    i = xs[i] = 2
    print(i, xs)
    total = count = 0.0
    print(total, count)


if __name__ == "__main__":
    main()
