from pydantic import BaseModel, ConfigDict


class Open(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str


def wrong() -> int:
    return "a"


def main() -> None:
    print(wrong())


if __name__ == "__main__":
    main()
