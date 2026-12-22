import os

from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict, SettingsError  # type: ignore


class FromFile(BaseSettings):
    model_config = SettingsConfigDict(env_file="tests/web/data/settings_file.env", extra="ignore")

    app_name: str = "default"
    debug: bool = False
    workers: int = 1
    ratio: float = 0.5
    tags: list[str] = []
    secret: SecretStr = SecretStr("none")
    empty: str = "unset"
    missing: str = "kept"


class Strict(BaseSettings):
    model_config = SettingsConfigDict(env_file="tests/web/data/settings_file.env")

    app_name: str = "default"
    debug: bool = False
    workers: int = 1
    ratio: float = 0.5
    tags: list[str] = []
    secret: SecretStr = SecretStr("none")
    empty: str = "unset"


class Bad(BaseSettings):
    model_config = SettingsConfigDict(env_file="tests/web/data/settings_bad.env", extra="ignore")

    workers: int = 1
    ratio: float = 0.5
    debug: bool = False


class Listed(BaseSettings):
    model_config = SettingsConfigDict(env_file="tests/web/data/settings_list.env")

    tags: list[str] = []


class FromEnv(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    path: str = ""
    absent: int = 7


class Prefixed(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TT_SETTINGS_TEST_", extra="ignore")

    host: str = "localhost"
    port: int = 8000


class Aliased(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    search_path: str = Field("none", validation_alias="PATH")
    other: str = Field("none", validation_alias="TT_SETTINGS_TEST_OTHER")


class Needed(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    api_key: str
    retries: int = 3


FROM_ENV = FromEnv()


def show(error: ValidationError) -> None:
    print(error)


def main() -> None:
    print(FromFile())
    print(FromFile().secret.get_secret_value() == " padded value ")
    print(FromFile(workers=9, app_name="init"))
    try:
        Strict()
    except ValidationError as e:
        show(e)
    try:
        Bad()
    except ValidationError as e:
        show(e)
    try:
        Listed()
    except SettingsError as e:
        print(e)
    print(FROM_ENV.path == os.environ["PATH"], FROM_ENV.absent)
    print(FromEnv(path="given").path)
    print(Prefixed())
    print(Prefixed(port=1))
    print(Aliased().search_path == os.environ["PATH"], Aliased().other)
    try:
        Needed()
    except ValidationError as e:
        show(e)
    print(Needed(api_key="k"))


if __name__ == "__main__":
    main()
