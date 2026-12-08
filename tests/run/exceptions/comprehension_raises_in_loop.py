def main() -> None:
    caught = 0
    for d in [1, 0, 7, 2, 0, 3]:
        try:
            xs = [10 // (k - d) for k in range(4)]
            print(xs)
        except ZeroDivisionError:
            caught += 1
    print(caught)
    words = ["a", "bb", "ccc"]
    for cut in [5, 2, 1, 4]:
        try:
            print(sorted({w * (len(w) // (len(w) - cut)) for w in words}))
        except ZeroDivisionError:
            print("cut", cut)


if __name__ == "__main__":
    main()
