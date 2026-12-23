import limits
from limits import MAX_NAME, WORD
from pydantic import BaseModel, Field, ValidationError

HIGHEST = -limits.LOWEST


class Reading(BaseModel):
    value: float = Field(ge=limits.LOWEST, le=HIGHEST)
    name: str = Field(max_length=MAX_NAME, pattern=WORD)


def read(value: float, name: str) -> str:
    try:
        return repr(Reading(value=value, name=name))
    except ValidationError as e:
        return str(e)


def main() -> None:
    print(read(50.0, "abc"))
    print(read(-50.5, "ABC"))
    print(read(51.0, "abcdefghi"))


if __name__ == "__main__":
    main()
