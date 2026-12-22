from pydantic import BaseModel, ConfigDict


class Open(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str


def main() -> None:
    print(repr(Open(name="a")))


if __name__ == "__main__":
    main()
