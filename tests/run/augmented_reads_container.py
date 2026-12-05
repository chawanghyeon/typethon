def main() -> None:
    xs = [1, 2, 3]
    xs[0] += len(xs)
    xs[xs[1]] += xs[0] * 10
    d = {"a": 1, "b": 2}
    d["a"] += d["b"]
    m = [[1], [2]]
    m[0] += m[1]
    words = {"k": ["x"]}
    words["k"] += words["k"]
    s = ["ab"]
    s[0] += s[0]
    print(xs, d, m, words, s)


if __name__ == "__main__":
    main()
