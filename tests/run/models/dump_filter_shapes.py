from typing import Any

from pydantic import BaseModel


class Address(BaseModel):
    city: str
    street: str = "main"


class Account(BaseModel):
    meta: dict[str, int]
    homes: dict[str, Address]
    blob: Any
    first: Address
    second: Address


def main() -> None:
    account = Account.model_validate_json(
        '{"meta": {"open": 1, "secret": 2}, "homes": {"a": {"city": "x"}, "b": {"city": "y"}},'
        ' "blob": {"open": [1], "secret": {"k": 1}, "rows": [{"a": 1, "b": 2}, {"a": 3}]},'
        ' "first": {"city": "p"}, "second": {"city": "q"}}'
    )
    print(account.model_dump_json(exclude={"meta": {"secret"}}))
    print(account.model_dump(exclude={"meta": {"secret"}, "blob": {"secret", "rows"}}))
    print(account.model_dump_json(include={"meta": {"open"}, "blob": {"rows": {"__all__": {"a"}}}}))
    print(account.model_dump_json(include={"homes": {"__all__": {"city"}}}))
    print(account.model_dump_json(include={"homes"}, exclude={"homes": {"a": True, "__all__": {"street"}}}))
    print(account.model_dump_json(exclude={"__all__": {"street"}, "meta": True, "blob": True, "homes": True}))


if __name__ == "__main__":
    main()
