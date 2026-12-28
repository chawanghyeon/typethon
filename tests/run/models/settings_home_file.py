import os

from pydantic_settings import BaseSettings, SettingsConfigDict

FILE = "tt_lib2_home.env"


class App(BaseSettings):
    model_config = SettingsConfigDict(env_file=("tt_lib2_none.env", "~/tt_lib2_home.env"), extra="ignore")

    tt_lib2_color: str = "default"


def main() -> None:
    os.environ["HOME"] = os.getcwd()
    print(os.path.expanduser("~") == os.getcwd())
    with open(FILE, "w") as f:
        f.write("TT_LIB2_COLOR=green\n")
    try:
        print(App())
    finally:
        os.remove(FILE)


if __name__ == "__main__":
    main()
