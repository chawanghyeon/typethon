from sqlmodel import Field, Relationship, SQLModel


class Team(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str


def main() -> None:
    print(Team(name="x").name)


if __name__ == "__main__":
    main()
