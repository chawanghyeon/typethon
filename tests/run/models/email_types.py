from pydantic import BaseModel, EmailStr, NameEmail, ValidationError


class Contact(BaseModel):
    email: EmailStr
    backup: EmailStr | None = None
    cc: list[EmailStr] = []
    sender: NameEmail | None = None


def attempt(text: str) -> str:
    try:
        return repr(Contact(email=text))
    except ValidationError as e:
        return str(e)


def main() -> None:
    for text in [
        "alice@example.com",
        "Alice.Smith@EXAMPLE.Com",
        "Info@Example.com",
        "  padded@example.org  ",
        "Fred Bloggs <fred@example.com>",
        '"Fred @ Bloggs" <fred@example.com>',
        "user+tag@sub.example.co.uk",
        "ünï@example.com",
        "a@münchen.de",
        "a@xn--mnchen-3ya.de",
        "",
        "abc",
        "a@",
        "@b.com",
        "a@b",
        "a@b..com",
        "a b@c.com",
        "a@-b.com",
        "a@b_c.com",
        "a@example.invalid",
        "a@[127.0.0.1]",
        "<a@b.com",
        "x" * 70 + "@example.com",
        "a@" + "b" * 64 + ".com",
        "a\nb@example.com",
    ]:
        print(attempt(text))
    c = Contact(
        email="One@Example.com",
        backup=None,
        cc=["Two@Example.COM", "Three@example.net"],
        sender=NameEmail("Al", "al@example.com"),
    )
    print(c)
    print(repr(c))
    sender = NameEmail("Al", "al@example.com")
    print(sender, repr(sender), sender == NameEmail("Al", "al@example.com"), sender == NameEmail("Al", "x@example.com"))
    print(NameEmail("A@B", "a@b.com"))
    try:
        Contact(email="ok@example.com", cc=["good@example.com", "bad", "worse@"])
    except ValidationError as e:
        print(e)
    d = Contact.model_validate_json('{"email": "Z@X.com", "cc": ["y@w.org"], "sender": "Zed Zeta <zed@Example.com>"}')
    print(repr(d))
    print(d.model_dump_json())
    for text in ['{"email": "nope"}', '{"email": 5}', '{"email": "a@b.com", "sender": "no at"}']:
        try:
            Contact.model_validate_json(text)
        except ValidationError as e:
            print(e)


if __name__ == "__main__":
    main()
