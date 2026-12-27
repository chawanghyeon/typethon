import typedpkg
from typedpkg import pick
from typedpkg.shapes import unit


def main() -> None:
    text = "one two two"
    n: int = typedpkg.count(text, "o")
    table: dict[str, int] = typedpkg.table(text)
    found: str | None = typedpkg.found(text, "z")
    whole: list[int] = pick([1, 2])
    area: float = unit().grown(1.0).area
    print(n, table, found, whole, area, typedpkg.LIMIT, unit().label())
