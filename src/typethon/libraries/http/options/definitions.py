from __future__ import annotations


def option_texts(text: str) -> list[str]:
    out: list[str] = []
    start = 0
    quoted = False
    escape = False
    for at, letter in enumerate(text):
        if escape:
            escape = False
        elif letter == "\\":
            escape = quoted
        elif letter == '"':
            quoted = not quoted
        elif letter == ";" and not quoted:
            out.append(text[start:at].strip())
            start = at + 1
    out.append(text[start:].strip())
    return out


def percent_octets(text: str) -> bytes:
    pieces = text.split("%")
    out: list[bytes] = [pieces[0].encode("utf-8")]
    for piece in pieces[1:]:
        try:
            out.append(bytes([int(piece[:2], 16)]))
            out.append(piece[2:].encode("utf-8"))
        except ValueError:
            out.append(b"%" + piece.encode("utf-8"))
    return b"".join(out)


def charset_text(data: bytes, charset: str) -> str:
    try:
        return data.decode(charset, "replace")
    except LookupError:
        return data.decode("latin-1")


def percent_decoded(text: str) -> str:
    parts = text.split("'", 2)
    if len(parts) < 3:
        return text
    return charset_text(percent_octets(parts[2]), "utf-8" if parts[0] == "" else parts[0])


def unquoted_text(text: str) -> str:
    if len(text) > 1:
        if text.startswith('"') and text.endswith('"'):
            return text[1 : len(text) - 1].replace("\\\\", "\\").replace('\\"', '"')
        if text.startswith("<") and text.endswith(">"):
            return text[1 : len(text) - 1]
    return text


def header_charset(kind: str) -> str | None:
    texts = option_texts(kind)
    for option in texts[1:]:
        name, _, value = option.partition("=")
        key = name.strip().lower()
        if key == "charset" or key == "charset*":
            found = unquoted_text(value.strip())
            if key == "charset*" and found.count("'") > 1:
                found = percent_decoded("''" + found.split("'", 2)[2])
            return found.lower() if found.isascii() else None
    return None
