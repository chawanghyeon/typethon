from pathlib import Path


class Magic:
    DOMAIN_MAP: dict[str, str] = {"a": "b"}  # noqa: RUF012
    LIMIT: int = 3

    @staticmethod
    def fix(s: str) -> str:
        return Magic.DOMAIN_MAP.get(s, s)

    @classmethod
    def all(cls) -> list[str]:
        return sorted(cls.DOMAIN_MAP)[: cls.LIMIT]


class Conf:
    base: str = "u"
    names: list[str] = ["x"]  # noqa: RUF012

    def __init__(self, n: int) -> None:
        self.n: int = n

    def show(self) -> str:
        return f"{self.base}{self.n}{self.names}"


def size(item: str | Path | int) -> str:
    if isinstance(item, (str, Path)):
        return "text " + str(item)
    return "int"


def main() -> None:
    print(Magic.fix("a"), Magic.all(), Conf(3).show())
    print(size("a"), size(Path("b")), size(3))


if __name__ == "__main__":
    main()
