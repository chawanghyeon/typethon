from dataclasses import dataclass
from typing import ClassVar


class Settings:
    sampler: str | None = None
    limit: int | None = None
    names: list[str] | None = None

    def show(self) -> str:
        return f"{self.sampler} {self.limit}"


class Fast(Settings):
    sampler: str | None = "euler"
    limit = None


@dataclass
class Row:
    kind: ClassVar[str | None] = None
    size: int = 1


class Pool:
    current: str | None = None

    @staticmethod
    def choose(name: str) -> None:
        Pool.current = name


def main() -> None:
    print(Settings().show(), Fast().show(), Settings.sampler)
    print(Settings().names is None)
    print(Row(), Row.kind, Row(2).kind)
    print(Pool.current)
    Pool.choose("a")
    print(Pool.current)


if __name__ == "__main__":
    main()
