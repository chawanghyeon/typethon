from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Count(BaseModel):
    n: int | None = None
    x: float | None = None


class Note(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=3)
    more: str | None = None


def read(text: str) -> str:
    try:
        return repr(Count.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def noted(text: str) -> str:
    try:
        return repr(Note.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def build(text: str) -> str:
    try:
        return repr(Note(text=text, more=text))
    except ValidationError as e:
        return str(e)


def main() -> None:
    for key in ("n", "x"):
        for value in ("\\u00a042\\u3000", "\\u008542", " 42\\t", "\\u001f42", "\\u200b42", " \\u2028 "):
            print(read('{"' + key + '": "' + value + '"}'))
    print(build("\x1fab\x1c"), noted('{"text": "\\u001fab\\u001c"}'))
    print(build("\u3000abc\x85"), noted('{"text": "\\u3000abc\\u0085"}'))
    print(build("\x1eabc \x1d "), noted('{"text": "\\u001eabc \\u001d "}'))
    print(build("\u200babc\ufeff"), noted('{"text": "\\u200babc\\ufeff"}'))
    print(build(" \u2003\u1680ab \t"), noted('{"text": " \\u2003\\u1680ab \\t"}'))


if __name__ == "__main__":
    main()
