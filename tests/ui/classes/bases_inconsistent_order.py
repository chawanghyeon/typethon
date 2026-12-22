class A:
    def one(self) -> int:
        return 1


class B(A):
    def two(self) -> int:
        return 2


class C(A, B):
    pass


def main() -> None:
    print(C().one())


if __name__ == "__main__":
    main()
