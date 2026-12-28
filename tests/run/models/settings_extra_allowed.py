import os

from pydantic_settings import BaseSettings, SettingsConfigDict

FILE = "tt_settings_extra_allowed.env"


class Prefixed(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TT_extra_", env_file="tt_settings_extra_allowed.env", extra="allow")

    port: int = 1


class Exact(BaseSettings):
    model_config = SettingsConfigDict(env_file="tt_settings_extra_allowed.env", extra="allow", case_sensitive=True)

    TT_extra_port: int = 1


def main() -> None:
    with open(FILE, "w") as f:
        f.write("TT_extra_port=5\nTT_extra_Color=red\nColor=blue\nother=7\nport=9\nblank=\n")
    try:
        print(Prefixed().model_dump_json())
        print(Prefixed(port=2, more=[1, 2]).model_dump_json())
        print(Exact().model_dump_json())
        print(sorted(Prefixed().model_extra))  # type: ignore
    finally:
        os.remove(FILE)
    print(Prefixed().model_dump_json())


if __name__ == "__main__":
    main()
