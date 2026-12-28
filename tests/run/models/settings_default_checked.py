from pydantic import Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Limited(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="tt_checked_", extra="ignore")

    port: int = Field(default=0, gt=0)
    host: str = " Base "

    @field_validator("host")
    @classmethod
    def clean(cls, value: str) -> str:
        return value.strip().lower()


class Unchecked(Limited):
    model_config = SettingsConfigDict(validate_default=False)


class OneUnchecked(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    tt_checked_port: int = Field(default=0, gt=0, validate_default=False)


def main() -> None:
    try:
        print(repr(Limited()))
    except ValidationError as e:
        print(e)
    print(repr(Limited(port=8)))
    print(repr(Limited(port=8, host=" Given ")))
    print(repr(Unchecked()), repr(OneUnchecked()))


if __name__ == "__main__":
    main()
