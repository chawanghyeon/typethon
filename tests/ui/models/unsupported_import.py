from pydantic import BaseModel, EmailStr


class User(BaseModel):
    email: EmailStr


def main() -> None:
    print(repr(User(email="a@b.c")))


if __name__ == "__main__":
    main()
