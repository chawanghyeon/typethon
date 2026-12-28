import os

from pydantic import AliasChoices, Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class App(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    port: int = Field(80, validation_alias=AliasChoices("TT_LIB2_C_PORT", "TT_LIB2_D_PORT"))
    size: int = Field(1, gt=0, validation_alias=AliasChoices("tt_lib2_c_size", "tt_lib2_d_size"))


def main() -> None:
    os.environ["TT_LIB2_D_PORT"] = "eighty"
    os.environ["TT_LIB2_D_SIZE"] = "-4"
    try:
        print(App())
    except ValidationError as e:
        print(e.error_count())
        for error in e.errors():
            print(error["loc"], error["msg"])


if __name__ == "__main__":
    main()
