import binascii

from typethon.middle.library import Library, defined_in


def refuses_excess_padding() -> bool:
    try:
        binascii.a2b_base64(b"abcd=", strict_mode=True)
    except binascii.Error:
        return True
    return False


LIBRARY = Library(
    "binascii",
    sources=defined_in("binascii"),
    host={
        "EXCESS_PADDING": int(refuses_excess_padding()),
        "READS_ON": int(binascii.a2b_base64(b"YQ==Yg==") != b"a"),
    },
)
