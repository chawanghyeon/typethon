import warnings


class ToolWarning(UserWarning):
    pass


def old(name: str) -> str:
    warnings.warn(f"{name} is old", DeprecationWarning, stacklevel=2)
    return name


def here(text: str) -> None:
    warnings.warn(text)
    warnings.warn(text, ToolWarning)


def through(name: str) -> str:
    return old(name)


def caught(text: str) -> str:
    try:
        warnings.warn(text, RuntimeWarning)
    except RuntimeWarning as error:
        return f"{type(error).__name__}: {error}"
    return "not raised"


class Box:
    def __init__(self, size: int) -> None:
        if size < 0:
            warnings.warn("a negative size", ToolWarning, stacklevel=2)
        self.size: int = size
