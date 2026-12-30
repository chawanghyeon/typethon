from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, ValidationError

Tag = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[a-zA-Z]+$", max_length=5)]


def marked(text: str) -> str:
    return f"{text}x"


class Note(BaseModel):
    tag: Tag = "GENERAL"
    code: Annotated[str, StringConstraints(to_upper=True), Field(min_length=2)]
    late: Annotated[str, AfterValidator(marked), StringConstraints(to_upper=True, pattern="^[A-Z]*X$")] = "none"
    both: Annotated[str, StringConstraints(to_lower=True, to_upper=True)] = "Both"
    maybe: Annotated[str | None, StringConstraints(to_lower=True)] = None
    same: Annotated[str, StringConstraints(to_lower=False)] = "Same"


def main() -> None:
    print(Note(code="ab"))
    print(Note(tag=" AbC ", code="ß1", late="q", both="xY", maybe="MAY", same="S"))
    print(Note.model_validate_json('{"tag": "ZED", "code": "ab", "maybe": "NO", "late": "a"}').model_dump_json())
    for text in ('{"code": "a"}', '{"code": "ab", "tag": "TOOLONG"}', '{"code": "ab", "tag": "a1", "late": "1"}'):
        try:
            print(Note.model_validate_json(text))
        except ValidationError as e:
            print(e)
    print(Note.model_json_schema())


if __name__ == "__main__":
    main()
