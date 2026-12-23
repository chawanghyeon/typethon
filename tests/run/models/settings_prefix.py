from pydantic_settings import BaseSettings, SettingsConfigDict


class Prefixed(BaseSettings):
    model_config = SettingsConfigDict(env_file="tests/web/data/settings_prefix.env", env_prefix="TT_PRE_")

    host: str = "localhost"
    workers: int = 1


class Layered(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("tests/web/data/settings_prefix.env", "tests/web/data/settings_blank.env"),
        env_prefix="TT_PRE_",
        env_ignore_empty=True,
        extra="ignore",
    )

    workers: int = 1
    note: str = "unset"


def main() -> None:
    print(Prefixed())
    print(Layered())


if __name__ == "__main__":
    main()
