from pathlib import Path

from pydantic import BaseModel


class A(BaseModel):
    one: Path
    many: list[Path]
    keyed: dict[Path, int] = {}
    held: dict[str, Path] = {}


def main() -> None:
    print(A.model_json_schema())


if __name__ == "__main__":
    main()
