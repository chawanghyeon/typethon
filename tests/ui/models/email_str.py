from pydantic import BaseModel, EmailStr, NameEmail


class Contact(BaseModel):
    email: EmailStr
    sender: NameEmail


def main() -> None:
    print(Contact)


if __name__ == "__main__":
    main()
