from sqlmodel import Field, SQLModel

FILE = "13_membership_renewals.db"
FEES = {"single": 4800, "joint": 7900}


class MemberBase(SQLModel):
    name: str = Field(index=True, min_length=2, max_length=50)


def main() -> None:
    print(MemberBase(name="abc"), FILE)


if __name__ == "__main__":
    main()
