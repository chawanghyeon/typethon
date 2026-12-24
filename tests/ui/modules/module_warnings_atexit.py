import atexit
import contextvars
import warnings


def warned(text: str) -> str:
    warnings.warn(text, stacklevel=2)
    return text
