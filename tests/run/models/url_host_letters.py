from pydantic import BaseModel, EmailStr, HttpUrl, ValidationError


class Link(BaseModel):
    url: HttpUrl


class Person(BaseModel):
    email: EmailStr


def main() -> None:
    hosts = ["München.de", "VIỆT.vn", "cafe\u0301.fr", "STRAẞE.de", "ﬁsh.com", "①.com", "ΣΑΣ.gr", "a\u00adb。com"]
    for host in [*hosts, "a․b.com", "⒈com"]:  # noqa: RUF001
        try:
            url = HttpUrl(f"https://{host}/")
            print(url, url.host, url.unicode_host())
        except ValidationError as e:
            print(e)
    print(HttpUrl("https://\u2764\ufe0f.com/"), HttpUrl("https://caf%C3%89.fr"), HttpUrl("https://한국.kr"))
    print(HttpUrl("https://①②⑦.0.0.1/"))
    try:
        print(HttpUrl("https://℀.com/"))
    except ValidationError as e:
        print(e)
    print(Link.model_validate_json('{"url": "https://VIỆT.vn/a"}'))
    for email in ["a@München.de", "a@cafe\u0301.fr", "a@VIỆT.vn"]:
        print(Person(email=email).email)


if __name__ == "__main__":
    main()
