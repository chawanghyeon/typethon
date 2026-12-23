from typing import Annotated, Final

from pydantic import BaseModel, Field, StringConstraints, ValidationError, conint, conlist

from typethon import own

LOWEST: Final = -50.0
HIGHEST: Final[float] = 50.0
MAX_NAME = 2 * 4
WORD = "[a-z]+"
CODE: Final = "^" + WORD + "$"
TITLE = "Reading"
EXAMPLES = [LOWEST, 0.0, HIGHEST / 2]
STEPS: Final = (2, 3)
KEY = "readAt"
START = 3


class Reading(BaseModel):
    value: float = Field(ge=LOWEST, le=HIGHEST, title=TITLE, examples=EXAMPLES)
    name: str = Field(default="none", max_length=MAX_NAME, pattern=CODE, description=TITLE + " name")
    count: conint(ge=-MAX_NAME, le=MAX_NAME + 1) = START  # type: ignore
    tags: conlist(str, max_length=MAX_NAME // 4) = []  # type: ignore
    slug: Annotated[str, StringConstraints(min_length=START - 1)] = "ab"
    at: int = Field(START * 2, alias=KEY, multiple_of=START)
    delta: int = Field(default=0, gt=-1)


def read(value: float, name: str, count: int, tags: own[list[str]], at: int) -> str:
    try:
        return repr(Reading(value=value, name=name, count=count, tags=tags, readAt=at))
    except ValidationError as e:
        return str(e)


def main() -> None:
    print(repr(Reading(value=1.5)))
    print(read(-50.0, "abc", -8, ["a"], 3))
    print(read(-50.5, "ABC", -9, ["a", "b", "c"], 4))
    print(read(51.0, "abcdefghi", 10, [], 0))
    print(Reading.model_json_schema())
    print(LOWEST, HIGHEST, MAX_NAME, CODE, EXAMPLES, STEPS)


if __name__ == "__main__":
    main()
