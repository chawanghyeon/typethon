import os

from pydantic_settings import BaseSettings, SettingsConfigDict, SettingsError


class App(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    tt_lib2_names: list[str] = []
    tt_lib2_count: int = 0


def main() -> None:
    os.environ["TT_LIB2_COUNT"] = "many"
    print(App(tt_lib2_count=3))
    os.environ["TT_LIB2_NAMES"] = '["a", "b"]'
    print(App(tt_lib2_names=["x"], tt_lib2_count=3))
    os.environ["TT_LIB2_NAMES"] = "a,b"
    try:
        print(App(tt_lib2_names=["x"], tt_lib2_count=3))
    except SettingsError as e:
        print("SettingsError", e)


if __name__ == "__main__":
    main()
