from pydantic import BaseModel, TypeAdapter


class Names(BaseModel):
    by_id: dict[int, str]
    nested: dict[str, dict[int, bool]] = {}


class Marks(BaseModel):
    by_flag: dict[bool, int]
    inner: Names | None = None


TABLE = TypeAdapter(dict[int, list[int]])


def main() -> None:
    names = Names(by_id={2: "b", 1: "a", -3: "c"}, nested={"x": {7: True}})
    made = names.model_dump()
    print(made)
    print(made["by_id"][2], [key for key in made["by_id"]])
    print(Names.model_validate(made) == names)
    print(names.model_dump(mode="json"))
    print(names.model_dump_json(indent=1))
    marks = Marks(by_flag={True: 1, False: 0}, inner=names)
    print(marks.model_dump(exclude_none=True))
    print(marks.model_dump_json())
    print(TABLE.dump_python({1: [2]}), TABLE.dump_python({1: [2]}, mode="json"), TABLE.dump_json({1: [2]}))


if __name__ == "__main__":
    main()
