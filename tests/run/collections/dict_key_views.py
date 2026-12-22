def main() -> None:
    a = {"x": 1, "y": 2, "z": 3}
    b = {"y": 20, "z": 30, "w": 40}
    print(
        sorted(a.keys() & b.keys()),
        sorted(a.keys() | b.keys()),
        sorted(a.keys() - b.keys()),
        sorted(a.keys() ^ b.keys()),
    )
    print(sorted(a.keys() & {"x", "q"}), sorted(a.keys() - {"x"}), {"x", "q"} | a.keys() == {"x", "y", "z", "q"})
    print(a.keys() <= b.keys(), a.keys() & b.keys() == {"y", "z"}, {"x"} < a.keys(), a.keys() == {"x", "y", "z"})
    print(a.keys() > {"x"}, a.keys() >= a.keys(), a.keys() != b.keys())
    ints = {1: "a", 2: "b"}
    others = {2: "c", 3: "d"}
    print(ints.keys() & others.keys(), ints.keys() | others.keys(), ints.keys() - others.keys())
    common = a.keys() & b.keys()
    print(len(common), "y" in common, sorted(common))


if __name__ == "__main__":
    main()
