import os

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

FILE = "tt_settings_dicts_joined.env"


class Server(BaseModel):
    host: str = "localhost"
    port: int = 80


class App(BaseSettings):
    model_config = SettingsConfigDict(env_file="tt_settings_dicts_joined.env")

    tt_joined_limits: dict[str, int] = {}
    tt_joined_deep: dict[str, dict[str, int]] = {}
    tt_joined_ranks: dict[int, str] = {}
    tt_joined_names: list[str] = []
    tt_joined_server: Server = Server()


def main() -> None:
    os.environ["TT_JOINED_LIMITS"] = '{"b": 2, "a": 9}'
    os.environ["TT_JOINED_DEEP"] = '{"k": {"y": 2}, "m": {}}'
    os.environ["TT_JOINED_RANKS"] = '{"1": "one"}'
    os.environ["TT_JOINED_NAMES"] = '["x", "y"]'
    os.environ["TT_JOINED_SERVER"] = '{"host": "a.example"}'
    print(App())
    print(App(tt_joined_limits={"a": 1}))
    print(App(tt_joined_limits={"c": 3}, tt_joined_names=["z"]))
    print(App(tt_joined_limits={}, tt_joined_deep={"k": {"z": 3}}))
    print(App(tt_joined_ranks={2: "two"}, tt_joined_server=Server(port=8)))
    with open(FILE, "w") as f:
        f.write('TT_JOINED_LIMITS=\'{"c": 3, "a": 5}\'\n')
        f.write('TT_JOINED_DEEP=\'{"k": {"x": 1}}\'\n')
        f.write("TT_JOINED_NAMES='[\"file\"]'\n")
        f.write("TT_JOINED_SERVER='{\"port\": 7}'\n")
    try:
        print(App())
        print(App(tt_joined_limits={"d": 4}))
    finally:
        os.remove(FILE)


if __name__ == "__main__":
    main()
