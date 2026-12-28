def main() -> None:
    d: dict[str, int] = {"a": 1}
    print("a" not in d.keys())
    print(1 not in d.values())
    if 1 in d.values() and "a" in d.keys():
        print("x")


if __name__ == "__main__":
    main()
