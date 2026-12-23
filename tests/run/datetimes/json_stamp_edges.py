from datetime import date, datetime

from pydantic import BaseModel, ValidationError


class At(BaseModel):
    at: datetime


class On(BaseModel):
    on: date


def main() -> None:
    for text in ("-62140000000000", "-62135596801000", "-62135596800000", "1700000000.9999998", "1700000000.25"):
        try:
            print(At.model_validate_json('{"at": ' + text + "}").model_dump_json())
        except ValidationError:
            print("rejected", text)
    for text in ("-62135596800000", "-62135683200000"):
        try:
            print(On.model_validate_json('{"on": ' + text + "}").model_dump_json())
        except ValidationError:
            print("rejected", text)
    try:
        print(datetime.strptime("0000-10", "%Y-%j"))
    except ValueError:
        print("rejected 0000-10")
    print(datetime.strptime("0001-10", "%Y-%j"))


if __name__ == "__main__":
    main()
