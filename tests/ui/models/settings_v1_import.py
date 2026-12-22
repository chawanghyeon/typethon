from pydantic import BaseSettings


class Settings(BaseSettings):
    host: str = "localhost"


def main() -> None:
    print(Settings().host)


if __name__ == "__main__":
    main()
