def main() -> None:
    xs = list(range(5))
    ys = list(xs)
    ys.append(9)
    print(xs, ys, list("hé!"), list({3, 1, 2}))
    d = {"b": 2, "a": 1}
    print(list(d), list(d.keys()), list(d.values()), list(d.items()))
    print(list(enumerate("ab")), list(zip(xs, ["a", "b", "c"], strict=False)), list(reversed(xs)))
    print(list(x * x for x in xs if x % 2 == 0))
    print(sorted(d.items()), sorted(d.items(), key=lambda kv: kv[1], reverse=True))
    print(max(d.values()), sum(d.values()), sum(range(4)), sorted(enumerate("ba")))
    print(set(d.keys()) == {"a", "b"}, any(v > 1 for v in d.values()))
    words = ["b", "a"]
    copied = list(words)
    copied.sort()
    print(words, copied)


if __name__ == "__main__":
    main()
