from datetime import date
from decimal import Decimal
from pathlib import Path, PurePath
from uuid import UUID

import tinypkg


def opened(name: str) -> Path:
    path: Path = tinypkg.apply(Path, name)
    return path / "end"


def main() -> None:
    names: str = str(tinypkg.names(Path, date, Decimal)) + str(tinypkg.names(UUID, PurePath, kind=Path))
    print(names)
    print(opened("a//b"), str(tinypkg.apply(Decimal, "1.50")), str(tinypkg.apply(date, 2024, 2, 29)))
