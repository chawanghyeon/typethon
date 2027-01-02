from _mail_coding import Header

__all__ = ["Header"]

__lacks__ = {
    "decode_header": "typethon has no reader of encoded headers; keep the text you gave to the header",
    "make_header": "typethon has no reader of encoded headers; keep the text you gave to the header",
}
