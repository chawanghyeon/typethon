from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_nested_delimiter="__")

    host: str = "localhost"


def main() -> None:
    print(Settings().host)


if __name__ == "__main__":
    main()
