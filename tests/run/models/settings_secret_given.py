from datetime import time

from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings


class Inner(BaseModel):
    token: SecretStr
    size: int = Field(default=3, alias="Size")
    hidden: int = Field(default=1, exclude=True)


class Settings(BaseSettings):
    token: SecretStr = SecretStr("none")
    inner: Inner | None = None
    opens: time = time(9)
    backup: SecretStr | None = None


def shown(s: Settings) -> str:
    backup = "none" if s.backup is None else s.backup.get_secret_value()
    return f"{s.token.get_secret_value()} {backup} {s.opens} {sorted(s.model_fields_set)}"


def main() -> None:
    secret = SecretStr("kept")
    print(shown(Settings()))
    print(shown(Settings(token=SecretStr("abc"), opens=time(20))))
    print(shown(Settings(token="plain", backup=secret)))
    print(shown(Settings(backup=None)))
    nested = Settings(inner={"token": "deep", "Size": 4, "hidden": 9})
    if nested.inner is not None:
        print(nested.inner.token.get_secret_value(), nested.inner.size, nested.inner.hidden)
        print(sorted(nested.inner.model_fields_set))


if __name__ == "__main__":
    main()
