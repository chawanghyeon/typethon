import os

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Loose(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="tt_mixed_")

    host: str = "localhost"
    port: int = 80
    mode: str = "plain"
    token: str = Field("none", validation_alias="TT_mixed_Token")


class Exact(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="tt_mixed_", case_sensitive=True)

    host: str = "localhost"
    mode: str = "plain"


class Filled(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TT_MIXED_", env_ignore_empty=True)

    blank: str = "unset"
    host: str = "localhost"


def main() -> None:
    os.environ["Tt_Mixed_Host"] = "example.com"
    os.environ["TT_MIXED_PORT"] = "8080"
    os.environ["tt_mixed_mode"] = "fast"
    os.environ["tT_mIxEd_tOkEn"] = "abc"
    os.environ["Tt_Mixed_Blank"] = ""
    print(Loose())
    print(Exact())
    print(Filled())


if __name__ == "__main__":
    main()
