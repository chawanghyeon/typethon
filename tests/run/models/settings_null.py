import os

from pydantic import ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

FILE = "tt_lib2_null.env"


class App(BaseSettings):
    model_config = SettingsConfigDict(env_file="tt_lib2_null.env", extra="ignore")

    tt_lib2_tags: list[str] = ["default"]
    tt_lib2_limits: dict[str, int] = {"a": 1}
    tt_lib2_word: str = "word"


def shown() -> None:
    try:
        print(App())
    except ValidationError as e:
        print(e)


def main() -> None:
    os.environ["TT_LIB2_TAGS"] = "null"
    os.environ["TT_LIB2_WORD"] = "null"
    shown()
    with open(FILE, "w") as f:
        f.write("TT_LIB2_TAGS='[\"file\"]'\nTT_LIB2_LIMITS=null\n")
    try:
        shown()
    finally:
        os.remove(FILE)


if __name__ == "__main__":
    main()
