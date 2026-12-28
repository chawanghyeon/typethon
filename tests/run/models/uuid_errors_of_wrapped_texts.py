from uuid import UUID

from pydantic import BaseModel, ValidationError


class Item(BaseModel):
    code: UUID


def read(text: str) -> None:
    try:
        print(repr(Item.model_validate_json(f'{{"code": "{text}"}}')))
    except ValidationError as e:
        print(e)


def main() -> None:
    short = "12345678-1234-5678-1234-5678123456"
    read(short)
    read("{" + short + "}")
    read("urn:uuid:" + short)
    read("urn:uuid:12345678-1234-5678-1234-56781234567890")
    read("{12345678-1234-567-1234-567812345678}")
    read("{" + short + "789}")
    read("urn:uuid:12345678-1234-5678-1234-56781234567x")
    read("{12345678-1234-5678-1234-56781234567x}")
    read("{12345678123456781234567812345678}")
    read("")
    read("12345678-1234-5678-1234-567812345678")


if __name__ == "__main__":
    main()
