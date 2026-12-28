from pydantic import BaseModel, EmailStr, ValidationError


class Contact(BaseModel):
    email: EmailStr


def read(text: str) -> None:
    try:
        found = Contact.model_validate({"email": text}).email
        print(ascii(text), len(found), ascii(found))
    except ValidationError as e:
        print(ascii(text), ascii(str(e)))


def main() -> None:
    read("\u00e9va@example.com")
    read("e\u0301va@example.com")
    read("jose\u0301.nun\u0303ez@example.com")
    read("nun\u0303ez@example.com")
    read("\u212ba@example.com")
    read("INFO\u0301@example.com")
    read("a\u037eb@example.com")
    read('"e\u0301 a"@example.com')


if __name__ == "__main__":
    main()
