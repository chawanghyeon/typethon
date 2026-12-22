def main() -> None:
    a = {"x": 1}
    b = {1: "y"}
    print(a.keys() & b.keys())
    print(a.items() & a.items())
    print(a.keys() + a.keys())
    print(a.values() & a.values())
    print(a.keys() & [1, 2])


if __name__ == "__main__":
    main()
