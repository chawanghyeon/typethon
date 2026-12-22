from pydantic import BaseModel, ValidationInfo, field_validator


class Signup(BaseModel):
    password: str
    confirm: str

    @field_validator("password")
    @classmethod
    def early(cls, value: str, info: ValidationInfo) -> str:
        return value + info.data["confirm"]

    @field_validator("confirm")
    @classmethod
    def whole(cls, value: str, info: ValidationInfo) -> str:
        print(info.config)
        return value


def main() -> None:
    print(Signup(password="a", confirm="a"))


if __name__ == "__main__":
    main()
