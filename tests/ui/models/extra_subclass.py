from pydantic import BaseModel, ConfigDict, RootModel


class Base(BaseModel):
    name: str


class Open(Base):
    model_config = ConfigDict(extra="allow")


class Names(RootModel[list[str]]):
    model_config = ConfigDict(extra="allow")


def main() -> None:
    print(Open(name="a"), Names(["b"]))


if __name__ == "__main__":
    main()
