from pydantic import BaseModel, EmailStr, ValidationError


class Contact(BaseModel):
    email: EmailStr


def read(text: str) -> None:
    try:
        found = Contact.model_validate({"email": text}).email
        print(ascii(text), len(found), ascii(found))
    except ValidationError as e:
        print(ascii(text), ascii(str(e)))


def main() -> None:
    read("x@\u05d0\u05d1.com")
    read("x@\u05d0a.com")
    read("x@a\u05d0.com")
    read("x@1\u05d0.com")
    read("x@\u05d01.com")
    read("x@\u05d01-\u05d1\u05b0.com")
    read("x@\u0628\u0661.com")
    read("x@\u06281\u0661.com")
    read("x@\u0628\u0661\u06f1.com")
    read("x@\u06f1a.com")
    read("x@a\u0661.com")
    read("x@\u0645\u0645.com")
    read("x@\u0645\u0640\u0645.com")
    read("x@a\u2665b.com")
    read("x@\u0b15\u0b72.com")
    read("a@collecci\u00f3.cat")
    read("a@col\u00b7lecci\u00f3.cat")
    read("a@a\u00b7b.com")
    read("a@\u30a2\u30fb\u30a4.jp")
    read("a@a\u30fb\u6f22.jp")
    read("a@a\u30fbb.jp")
    read("a@\u0375\u03b1.gr")
    read("a@\u03b1\u0375.gr")
    read("a@\u05d0\u05f3.com")
    read("a@a\u05f3.com")
    read("a@xn--a-0hc.com")


if __name__ == "__main__":
    main()
