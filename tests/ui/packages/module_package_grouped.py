import tinypkg
from tinypkg import CodedError


def grouped() -> str:
    said = "none"
    try:
        tinypkg.fail("own")
    except* tinypkg.TinyError:
        said = "caught"
    return said


def several() -> str:
    said = "none"
    try:
        tinypkg.fail("coded")
    except* (KeyError, CodedError):
        said = "caught"
    return said
