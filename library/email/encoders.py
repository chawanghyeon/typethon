from _mail_message import encode_7or8bit, encode_base64, encode_noop

__all__ = ["encode_7or8bit", "encode_base64", "encode_noop"]

__lacks__ = {
    "encode_quopri": "write `set_content(text, cte=\"quoted-printable\")` of an `EmailMessage`",
}
