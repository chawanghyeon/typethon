from typing import Self

from typethon import inout


class Lease:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.open: bool = False

    def __enter__(self: inout[Self]) -> Self:
        self.open = True
        return self

    def __exit__(self: inout[Self], kind: object, error: object, trace: object) -> None:
        self.open = False
        print("closed", self.name)

    def used(self) -> str:
        return f"{self.name} {self.open}"


class Pool:
    def __init__(self) -> None:
        self.given: int = 0

    def lease(self: inout[Self], name: str) -> Lease:
        self.given += 1
        return Lease(f"{name}{self.given}")


class Owner:
    def __init__(self) -> None:
        self.pool: Pool = Pool()

    def work(self: inout[Self]) -> str:
        with self.pool.lease("own") as held:
            return held.used()


def main() -> None:
    pool = Pool()
    with pool.lease("a") as first, pool.lease("b") as second:
        print(first.used(), second.used())
    try:
        with pool.lease("c"):
            raise ValueError("stopped")
    except ValueError as e:
        print(e, pool.given)
    owner = Owner()
    print(owner.work(), owner.pool.given)


if __name__ == "__main__":
    main()
