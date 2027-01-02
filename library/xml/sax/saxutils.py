__all__ = ["escape", "quoteattr", "unescape"]
__lacks__ = {
    "XMLFilterBase": "build the elements with `xml.etree.ElementTree`",
    "XMLGenerator": "build the elements with `xml.etree.ElementTree`",
    "prepare_input_source": "build the elements with `xml.etree.ElementTree`",
}


def replaced(data: str, entities: dict[str, str] | None) -> str:
    text = data
    if entities is not None:
        for key in entities:
            text = text.replace(key, entities[key])
    return text


def escape(data: str, entities: dict[str, str] | None = None) -> str:
    return replaced(data.replace("&", "&amp;").replace(">", "&gt;").replace("<", "&lt;"), entities)


def unescape(data: str, entities: dict[str, str] | None = None) -> str:
    return replaced(data.replace("&lt;", "<").replace("&gt;", ">"), entities).replace("&amp;", "&")


def quoteattr(data: str, entities: dict[str, str] | None = None) -> str:
    known: dict[str, str] = {}
    if entities is not None:
        for key in entities:
            known[key] = entities[key]
    known["\n"] = "&#10;"
    known["\r"] = "&#13;"
    known["\t"] = "&#9;"
    text = escape(data, known)
    if '"' not in text:
        return f'"{text}"'
    if "'" not in text:
        return f"'{text}'"
    return '"' + text.replace('"', "&quot;") + '"'
