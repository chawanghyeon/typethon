def main() -> None:
    s = "k"
    print(s, {s: 1})
    p = ("x", "y")
    print(p, [p])
    q = (1, "z")
    print({q: 2}, q)


if __name__ == "__main__":
    main()
