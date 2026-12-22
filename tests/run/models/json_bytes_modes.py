from pydantic import BaseModel, ConfigDict, ValidationError


class Plain(BaseModel):
    data: bytes


class Packed(BaseModel):
    model_config = ConfigDict(val_json_bytes="base64", ser_json_bytes="base64")

    plain: Plain
    chunks: list[bytes]
    first: bytes | None = None


class Only(BaseModel):
    model_config = ConfigDict(ser_json_bytes="base64")

    data: bytes


def failed(text: str) -> str:
    try:
        return str(Packed.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def main() -> None:
    packed = Packed.model_validate_json(
        '{"plain": {"data": "hello"}, "chunks": ["aGVsbG8=", "d29ybGQ="], "first": "aGk="}'
    )
    print(packed.plain.data, packed.chunks, packed.first)
    print(packed.model_dump_json())
    print(Plain(data=b"caf\xc3\xa9").model_dump_json())
    print(Only(data=b"\xfb\xff").model_dump_json())
    print(Packed.model_validate_json('{"plain": {"data": "x"}, "chunks": ["Pz8-", "Pz8+", ""]}').chunks)
    for text in [
        '{"plain": {"data": "x"}, "chunks": ["SGVsbG8"]}',
        '{"plain": {"data": "x"}, "chunks": ["SGVs!G8="]}',
        '{"plain": {"data": "x"}, "chunks": ["SGVsbG9="]}',
        '{"plain": {"data": "x"}, "chunks": ["a"]}',
        '{"plain": {"data": "x"}, "chunks": ["SG=V"]}',
        '{"plain": {"data": "x"}, "chunks": ["SGVsbA=", "SGVsbA==", "abc"]}',
        '{"plain": {"data": "x"}, "chunks": ["SGVsbG8=="]}',
        '{"plain": {"data": "x"}, "chunks": ["SGVsbA==="]}',
        '{"plain": {"data": "x"}, "chunks": ["SGVsbB=="]}',
        '{"plain": {"data": "x"}, "chunks": ["ab="]}',
        '{"plain": {"data": "x"}, "chunks": ["=="]}',
        '{"plain": {"data": "x"}, "chunks": [5]}',
    ]:
        print(failed(text))


if __name__ == "__main__":
    main()
