from pydantic import BaseModel, StringConstraints, ConfigDict
from typing import Annotated


class A(BaseModel):
    n: Annotated[int, StringConstraints(to_lower=True)]


class B(BaseModel):
    model_config = ConfigDict(str_to_upper=True)

    n: Annotated[str, StringConstraints(to_lower=True)]


def main() -> None:
    print(A(n=3), B(n="x"))


if __name__ == "__main__":
    main()
