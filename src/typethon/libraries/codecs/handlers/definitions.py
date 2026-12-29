from __future__ import annotations

from typing import Final, NoReturn

LACKING: Final = ("surrogateescape", "surrogatepass", "xmlcharrefreplace", "namereplace")


def handler_missing(errors: str, does: str) -> NoReturn:
    if errors in LACKING:
        raise NotImplementedError(f"typethon {does}, not '{errors}'")
    raise LookupError(f"unknown error handler name '{errors}'")


def decoder_missing(errors: str) -> NoReturn:
    handler_missing(errors, "decodes with strict, ignore, replace or backslashreplace")


def decoded_by(data: bytes, encoding: str, errors: str) -> str:
    if errors == "strict":
        return data.decode(encoding)
    if errors == "ignore":
        return data.decode(encoding, errors="ignore")
    if errors == "replace":
        return data.decode(encoding, errors="replace")
    if errors == "backslashreplace":
        return data.decode(encoding, errors="backslashreplace")
    try:
        return data.decode(encoding)
    except UnicodeDecodeError:
        pass
    decoder_missing(errors)


def encoded_by(text: str, encoding: str, errors: str) -> bytes:
    if errors in ("strict", "surrogateescape", "surrogatepass"):
        return text.encode(encoding)
    if errors == "ignore":
        return text.encode(encoding, errors="ignore")
    if errors == "replace":
        return text.encode(encoding, errors="replace")
    if errors == "backslashreplace":
        return text.encode(encoding, errors="backslashreplace")
    if errors == "xmlcharrefreplace":
        return text.encode(encoding, errors="xmlcharrefreplace")
    try:
        return text.encode(encoding)
    except UnicodeEncodeError:
        pass
    handler_missing(errors, "encodes with strict, ignore, replace, backslashreplace or xmlcharrefreplace")
