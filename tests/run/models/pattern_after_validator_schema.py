from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field


def trimmed(text: str) -> str:
    return text.strip()


class Note(BaseModel):
    first: Annotated[str, Field(pattern="^ ?[a-z]"), AfterValidator(trimmed), Field(pattern="^[a-z]+$", max_length=3)]
    second: Annotated[str, AfterValidator(trimmed), Field(pattern="^b")] = "b"


def main() -> None:
    print(Note.model_json_schema())
    print(Note(first=" abc", second=" b"))


if __name__ == "__main__":
    main()
