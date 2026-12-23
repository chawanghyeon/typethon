import pytest
from pydantic import AnyUrl, EmailStr, TypeAdapter, ValidationError

from typethon.diagnostics.errors import CompileError
from typethon.libraries.fastapi.openapi.links import normal_email, normal_url

URLS = (
    "https://example.com",
    "HTTPS://Example.COM:443/a/../b c?q=é#f g",
    "http://example.com:8080/%2e%2e/x",
    "http://10.0.0.1/x",
    "ws://example.com/a//b",
    "mailto:me@example.com",
)
REFUSED_URLS = ("https://", "https://bücher.example/", "http://1.2.3.4.5/", "http://example.com:99999/", "news:x")
EMAILS = ("me@Example.com", "first.last+tag@sub.example.org")
REFUSED_EMAILS = ("me", "me@", "me@example", "a..b@example.com", "me@bücher.example", "me@site.test")


@pytest.mark.parametrize("text", URLS)
def test_a_url_takes_the_form_pydantic_gives_it(text: str) -> None:
    assert normal_url(text) == str(TypeAdapter(AnyUrl).validate_python(text))


@pytest.mark.parametrize("text", EMAILS)
def test_an_email_takes_the_form_pydantic_gives_it(text: str) -> None:
    assert normal_email(text) == TypeAdapter(EmailStr).validate_python(text)


@pytest.mark.parametrize("text", REFUSED_URLS)
def test_a_url_typethon_cannot_normalize_is_refused(text: str) -> None:
    with pytest.raises(CompileError, match="as a URL"):
        normal_url(text)


@pytest.mark.parametrize("text", REFUSED_EMAILS)
def test_an_email_typethon_cannot_normalize_is_refused(text: str) -> None:
    with pytest.raises(CompileError, match="as an email address"):
        normal_email(text)


def test_an_email_pydantic_refuses_is_refused() -> None:
    for text in REFUSED_EMAILS[:4]:
        with pytest.raises(ValidationError):
            TypeAdapter(EmailStr).validate_python(text)
