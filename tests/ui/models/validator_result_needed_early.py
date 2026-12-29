import os

from pydantic import BaseModel, Field, field_validator

LIMIT = int(os.environ.get("LIMIT", "4000"))
KINDS = {"general", "work"}
SHOWN = [k.upper() for k in sorted(KINDS)]


class Store(BaseModel):
    content: str = Field(..., max_length=40)
    category: str = Field("general", max_length=50)

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: str):
        if v not in KINDS:
            raise ValueError("bad")
        return v


def main() -> None:
    print(Store(content="a"), SHOWN)


if __name__ == "__main__":
    main()
