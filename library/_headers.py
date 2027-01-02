__all__ = ["charset_in", "charset_text", "octets", "options_in", "percent_decoded", "unquoted"]


def options_in(text: str) -> list[str]:
    found: list[str] = []
    start = 0
    is_quoted = False
    before = ""
    for at, letter in enumerate(text):
        if letter == '"' and before != "\\":
            is_quoted = not is_quoted
        elif letter == ";" and not is_quoted:
            found.append(text[start:at].strip())
            start = at + 1
        before = letter
    found.append(text[start:].strip())
    return found


def octets(text: str) -> bytes:
    pieces = text.split("%")
    found = [pieces[0].encode()]
    for piece in pieces[1:]:
        try:
            found.append(int(piece[:2], 16).to_bytes(1, "big") + piece[2:].encode())
        except ValueError:
            found.append(b"%" + piece.encode())
    return b"".join(found)


def charset_text(data: bytes, charset: str) -> str:
    try:
        return data.decode(charset, "replace")
    except LookupError:
        return data.decode("latin-1")


def percent_decoded(text: str) -> str:
    parts = text.split("'", 2)
    if len(parts) < 3:
        return text
    return charset_text(octets(parts[2]), parts[0] or "utf-8")


def unquoted(text: str) -> str:
    if len(text) > 1:
        if text.startswith('"') and text.endswith('"'):
            return text[1:-1].replace("\\\\", "\\").replace('\\"', '"')
        if text.startswith("<") and text.endswith(">"):
            return text[1:-1]
    return text


def charset_in(kind: str) -> str | None:
    for option in options_in(kind)[1:]:
        name, _, value = option.partition("=")
        key = name.strip().lower()
        if key not in ("charset", "charset*"):
            continue
        found = unquoted(value.strip())
        if key == "charset*" and found.count("'") > 1:
            found = octets(found.split("'", 2)[2]).decode("utf-8", "replace")
        return found.lower() if found.isascii() else None
    return None
