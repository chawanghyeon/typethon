from functools import lru_cache


@lru_cache(maxsize=None)
def ways(count):
    return 1 if count < 2 else ways(count - 1) + ways(count - 2)


def main() -> None:
    print(ways(30))


if __name__ == "__main__":
    main()
