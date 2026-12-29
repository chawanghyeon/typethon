from typing import Annotated, Literal

from pydantic import BaseModel, Field, TypeAdapter, ValidationError


class Quantity(BaseModel):
    type: Literal["quantity"] = "quantity"
    at_least: int


class Between(BaseModel):
    type: Literal["between"]
    first: int
    last: int = 9


class Group(BaseModel):
    type: Literal["every", "neither"]
    of: list["Condition"]


Condition = Annotated[Quantity | Group | Between, Field(discriminator="type")]
Plain = Annotated[Between | Quantity, Field(discriminator="type")]


class Rule(BaseModel):
    when: Condition
    more: dict[str, Plain] = {}
    pair: tuple[int, Plain] | None = None
    loose: list[Plain | None] = []


Group.model_rebuild()
RULES = TypeAdapter(list[Condition])
ONE = TypeAdapter(Plain)
TABLE = TypeAdapter(dict[str, list[Plain]])


def tried(text: str) -> None:
    try:
        print(Rule.model_validate_json(text))
    except ValidationError as e:
        print(e)


def main() -> None:
    tried('{"when": {"type": "every", "of": [{"type": "quantity", "at_least": 2}]}}')
    tried('{"when": {"type": "every", "of": [{"type": "moon"}, {}, {"type": "quantity"}, 3]}}')
    tried('{"when": {"type": "between", "first": 1}, "more": {"a": {"type": "quantity", "at_least": "x"}}}')
    tried(
        '{"when": {"type": "between", "first": 1}, "pair": [1, {"type": "between", "first": 3}], "loose": [null, {}]}'
    )
    tried('{"when": {"type": "between", "first": 1}, "loose": [null, {"type": "between", "first": 3}]}')
    for text in ('[{"type": "between", "first": 1}]', '[{"type": "every", "of": [{"type": "no"}]}]', "[1]"):
        try:
            found = RULES.validate_json(text)
            print(found, RULES.dump_json(found))
        except ValidationError as e:
            print(e)
    try:
        print(ONE.validate_json('{"type": "quantity", "at_least": 1}'), TABLE.validate_python({"a": [{"type": "b"}]}))
    except ValidationError as e:
        print(e)
    print(Rule(when=Group(type="every", of=[Quantity(at_least=1)]), more={"a": Between(type="between", first=1)}))
    print(Rule.model_json_schema())


if __name__ == "__main__":
    main()
