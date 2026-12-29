def picked(names, suffixes=(".py",)):
    return [n for n in names if n.endswith(suffixes)]


def total(prices, extra=(1,)):
    return sum(prices) + sum(extra)


def main():
    print(picked(["a.py", "b.txt"]), picked(["a.py", "b.txt"], (".txt", ".md")))
    print(total([1, 2]), total([1, 2], (4, 5)))


if __name__ == "__main__":
    main()
