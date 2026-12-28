from pydantic import BaseModel, Field


class User(BaseModel):
    full_name: str = Field(alias="fullName")
    age: int = 0

    class Config:
        orm_mode = True
        from_attributes = True
        allow_population_by_field_name = True
        populate_by_name = True


def main() -> None:
    print(User(full_name="Ann", age=3))
    print(User.model_validate({"fullName": "Bo"}).full_name)


if __name__ == "__main__":
    main()
