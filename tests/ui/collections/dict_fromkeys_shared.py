def cells() -> list[int]:
    return [0]


def main() -> None:
    a = dict.fromkeys(["x", "y"], cells())
    b = dict.fromkeys(["x", "y"], [0] * 3)
    print(a, b)


if __name__ == "__main__":
    main()
