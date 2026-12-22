from pydantic import BaseModel, EmailStr


class Contact(BaseModel):
    primary: EmailStr
    others: list[EmailStr] | None = None
    unique: set[EmailStr] = set()
    by_name: dict[str, EmailStr] = {}


def main() -> None:
    print(Contact)


if __name__ == "__main__":
    main()
