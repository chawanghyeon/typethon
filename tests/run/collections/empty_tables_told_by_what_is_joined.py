def main() -> None:
    a = set()
    b = {}
    c = set()
    d = []
    e = []
    e.extend(str(k) for k in range(2))
    f = set()
    f.update(str(k) for k in range(2))
    print(e, sorted(f))
    for i in range(3):
        a |= {i}
        b |= {str(i): i}
        c.update([i, i + 1])
        d += [i]
    print(sorted(a), b, sorted(c), d)


if __name__ == "__main__":
    main()
