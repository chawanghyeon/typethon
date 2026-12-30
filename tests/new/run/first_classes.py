def main() -> None:
    xs = [3, 1, 2]
    for x in xs:
        print(x)
    print(len(xs))
    print(xs)
    xs.append(7)
    print(xs[3], xs[-1])
    xs[0] = 9
    print(sorted(xs), xs)
    ys = [x * 2 for x in xs if x > 1]
    print(ys, sum(ys), min(ys), max(ys))
    d = {"a": 1, "b": 2}
    d["c"] = 3
    for k, v in d.items():
        print(k, v)
    print(d)
    zs = []
    for i, x in enumerate(xs):
        zs.append(f"{i}:{x}")
    print(zs)
    for a, b in zip(xs, zs):
        print(a, b)
    print(any(x > 8 for x in xs), all(x > 8 for x in xs))
    s = {1, 2, 3, 2}
    print(s, 2 in s, len(s))
    match xs[0]:
        case 1:
            print("one")
        case 9 | 10:
            print("nine")
        case n if n > 3:
            print(n)
        case _:
            print("other")


if __name__ == "__main__":
    main()
