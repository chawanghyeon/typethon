from datetime import time

from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings


class Inner(BaseModel):
    token: SecretStr
    size: int = Field(default=3, alias="Size")
    hidden: int = Field(default=1, exclude=True)
    at: time = time(1)


class S(BaseSettings):
    inner: Inner | None = None
    name: str = "a"


def main() -> None:
    s = S(inner=Inner(token=SecretStr("abc"), Size=4, hidden=9))
    if s.inner is not None:
        print(s.inner.token.get_secret_value(), s.inner.size, s.inner.hidden, s.inner.at)
        print(sorted(s.inner.model_fields_set))
    print(sorted(s.model_fields_set))


if __name__ == "__main__":
    main()
