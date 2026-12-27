from pydantic import BaseModel, ConfigDict, ValidationError


class Tag(BaseModel):
    model_config = ConfigDict(str_to_lower=True)

    parts: list[str] = []


def read(text: str) -> str:
    try:
        return repr(Tag.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def main() -> None:
    print(read('{"parts": ["Q"]}'))


if __name__ == "__main__":
    main()
