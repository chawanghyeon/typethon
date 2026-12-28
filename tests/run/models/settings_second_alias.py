import os

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

FILE = "tt_lib2_alias.env"


class App(BaseSettings):
    model_config = SettingsConfigDict(env_file="tt_lib2_alias.env", extra="ignore")

    port: int = Field(80, validation_alias=AliasChoices("TT_LIB2_A_PORT", "TT_LIB2_B_PORT"))
    host: str = Field("none", validation_alias=AliasChoices("TT_LIB2_A_HOST", "TT_LIB2_B_HOST"))


def main() -> None:
    with open(FILE, "w") as f:
        f.write("TT_LIB2_A_PORT=1\nTT_LIB2_B_HOST=file\n")
    try:
        print(App())
        os.environ["TT_LIB2_B_PORT"] = "2"
        os.environ["TT_LIB2_A_HOST"] = "system"
        print(App())
        os.environ["TT_LIB2_A_PORT"] = "3"
        print(App())
    finally:
        os.remove(FILE)


if __name__ == "__main__":
    main()
