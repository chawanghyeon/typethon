from pydantic import BaseModel, TypeAdapter, ValidationError


class User(BaseModel):
    name: str


USERS = TypeAdapter(list[User])


def main() -> None:
    for data in (
        b'{"name": "a"}',
        b'{"name": "\xff"}',
        b'{"name": "ab\xe2\x82"}',
        b'\xef\xbb\xbf{"name": "a"}',
        b"",
        b"\n\n {\xff",
        b'{"name": "\xed\x95\x9c"}',
        b'[1, "\xc3"',
        b'{"na\xffme": 1}',
        b"x\xff",
    ):
        try:
            print(User.model_validate_json(data).name)
        except ValidationError as e:
            print(e)
    print(USERS.validate_json(b'[{"name": "x"}]'))
    text = '{"name": "t"}'
    print(User.model_validate_json(text), User.model_validate_json(text.encode()))


if __name__ == "__main__":
    main()
