from enum import Enum
from typing import Literal

from pydantic import BaseModel, ValidationError


class M(Enum):
    a = 1
    b = 2


class X(BaseModel):
    m: M | str | None = None
    n: M | bool | None = None
    k: M | int | None = None
    d: dict[str, M] = {}
    o: Literal[1, 2] = 2
    p: Literal[1, 2] | str | None = None


def show(text: str) -> None:
    try:
        print(X.model_validate_json(text).model_dump_json())
    except ValidationError as e:
        print(e)


def main() -> None:
    for v in ["true", "1.0", '"1"', "false", "2", "1.5"]:
        for k in ["m", "n", "k", "o", "p"]:
            show('{"' + k + '": ' + v + "}")
        show('{"d": {"z": ' + v + "}}")


if __name__ == "__main__":
    main()
