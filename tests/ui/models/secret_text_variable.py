from pydantic import BaseModel, SecretStr


class Login(BaseModel):
    user: str
    password: SecretStr


def build(text: str) -> Login:
    return Login(user="a", password=text)  # type: ignore


def main() -> None:
    print(repr(build("x")))


if __name__ == "__main__":
    main()
