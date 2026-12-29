from pydantic import BaseModel, TypeAdapter


class P(BaseModel):
    x: int


PS = TypeAdapter(list[P])


def read(body: bytes) -> P:
    return P.model_validate_json(body)


def main() -> None:
    print(PS.validate_json(b'[{"x": 1}]'))
    print(read(b'{"x": 2}'))


if __name__ == "__main__":
    main()
