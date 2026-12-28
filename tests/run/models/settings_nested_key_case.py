import os

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


class Server(BaseModel):
    host: str = "localhost"
    port: int = 80


class App(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    tt_lib2_server: Server = Server()


class Exact(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=True)

    TT_LIB2_SERVER: Server = Server()


def main() -> None:
    os.environ["TT_LIB2_SERVER"] = '{"HOST": "a.example", "Port": 5}'
    print(App())
    print(Exact())
    os.environ["TT_LIB2_SERVER"] = '{"host": "b.example", "port": "6"}'
    print(App())
    print(Exact())


if __name__ == "__main__":
    main()
