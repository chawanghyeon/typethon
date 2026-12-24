def main() -> None:
    d = {"a": (1, 2, "x"), "b": (3, 4, "y")}
    e = {k: (a, b) for k, (_, a, b) in d.items()}
    for k, (_, a, b) in d.items():
        print(k, a, b)
    print(e)


if __name__ == "__main__":
    main()
