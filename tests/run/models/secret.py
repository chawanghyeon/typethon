from pydantic import BaseModel, SecretStr, ValidationError


class Login(BaseModel):
    user: str
    password: SecretStr
    token: SecretStr | None = None


def main() -> None:
    a = Login(user="ann", password="s3cret")
    print(a)
    print(repr(a))
    print(a.password, repr(a.password), len(a.password), a.password.get_secret_value())
    print(a.model_dump_json())
    b = Login(user="bob", password=SecretStr(""), token=SecretStr("t"))
    print(repr(b), b.model_dump_json())
    print(a == Login(user="ann", password="s3cret"), a == b)
    c = Login.model_validate_json('{"user": "cy", "password": "pw", "token": null}')
    print(repr(c), c.password.get_secret_value())
    try:
        Login.model_validate_json('{"user": "dee", "password": 5}')
    except ValidationError as e:
        print(e)
    try:
        Login.model_validate_json('{"user": "dee"}')
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
