from pydantic import BaseModel, SecretStr


class Login(BaseModel):
    user: str
    password: SecretStr = "none"  # type: ignore


def main() -> None:
    print(repr(Login(user="a")))


if __name__ == "__main__":
    main()
