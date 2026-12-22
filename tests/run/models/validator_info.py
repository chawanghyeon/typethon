from pydantic import BaseModel, ValidationError, ValidationInfo, field_validator


class Signup(BaseModel):
    name: str
    password: str
    confirm: str
    nickname: str = "none"

    @field_validator("confirm")
    @classmethod
    def same(cls, value: str, info: ValidationInfo) -> str:
        if value != info.data["password"]:
            raise ValueError("passwords differ")
        return value

    @field_validator("*")
    @classmethod
    def not_blank(cls, value: str, info: ValidationInfo) -> str:
        if value == "":
            raise ValueError(info.field_name + " is blank")  # type: ignore
        return value


def main() -> None:
    print(repr(Signup(name="ann", password="pw", confirm="pw")))
    print(repr(Signup.model_validate_json('{"name": "bo", "password": "x", "confirm": "x", "nickname": "b"}')))
    for confirm in ("other", ""):
        try:
            Signup(name="ann", password="pw", confirm=confirm)
        except ValidationError as error:
            print(error)
    try:
        Signup.model_validate_json('{"name": "", "password": "x", "confirm": "y", "nickname": ""}')
    except ValidationError as error:
        print(error)


if __name__ == "__main__":
    main()
