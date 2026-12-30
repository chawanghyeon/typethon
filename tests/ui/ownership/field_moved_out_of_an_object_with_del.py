from __future__ import annotations

from typethon import own


class Res:
    def __init__(self, name: str) -> None:
        self.names: list[str] = [name]

    def __del__(self) -> None:
        print("del", self.names)


def plain(r: own[Res]) -> list[str]:
    return r.names


def opt(r: own[Res | None]) -> list[str]:
    if r is None:
        return []
    return r.names


def main() -> None:
    print(plain(Res("a")))
    print(opt(Res("b")))


if __name__ == "__main__":
    main()
