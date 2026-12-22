from functools import cache


class Box:
    @cache
    def size(self, n: int) -> int:
        return n


def main() -> None:
    print(Box().size(1))


if __name__ == "__main__":
    main()
