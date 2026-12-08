def main() -> None:
    xs = [3, 1, 3, 2]
    print(xs.index(3), xs.index(2), xs.count(3), xs.count(9))
    xs.remove(3)
    print(xs)
    xs.extend([7, 8])
    xs.extend(xs.copy())
    print(xs)
    del xs[0]
    del xs[-1]
    print(xs)
    words = ["a", "b", "a"]
    words.remove("a")
    print(words, words.index("a"), words.count("a"))
    words.clear()
    print(words, len(words))
    words.append("z")
    print(words)


if __name__ == "__main__":
    main()
