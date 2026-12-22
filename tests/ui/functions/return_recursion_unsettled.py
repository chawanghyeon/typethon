def depth(n: int):
    if n > 0:
        return depth(n - 1) + 1
    return 0


def main() -> None:
    print(depth(3))


if __name__ == "__main__":
    main()
