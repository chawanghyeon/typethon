from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    host: str = "localhost"


def main() -> None:
    print(Settings(_env_file="other.env").host)


if __name__ == "__main__":
    main()
