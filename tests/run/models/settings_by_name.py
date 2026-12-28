import os

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Named(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="web8_", populate_by_name=True)

    host: str = Field(default="localhost", alias="WEB8_SERVER")
    port: int = Field(default=80, validation_alias=AliasChoices("WEB8_HTTP", "WEB8_LISTEN"))
    mode: str = "plain"


class AliasOnly(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="web8_")

    host: str = Field(default="localhost", alias="WEB8_SERVER")


def main() -> None:
    print(Named())
    os.environ["WEB8_HOST"] = "by-name"
    os.environ["WEB8_PORT"] = "8080"
    print(Named())
    print(AliasOnly())
    os.environ["WEB8_SERVER"] = "by-alias"
    os.environ["WEB8_LISTEN"] = "9090"
    print(Named())
    print(AliasOnly())
    print(Named(port=1, host="given"))


if __name__ == "__main__":
    main()
