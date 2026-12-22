from typing import NewType

UserId = NewType("UserId", int)


def load(uid: UserId) -> int:
    return uid


def main() -> None:
    n = 3
    print(load(n))
    print(load(UserId(n)))


if __name__ == "__main__":
    main()
