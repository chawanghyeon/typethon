from typethon import Raw, own

__all__ = ["made", "place_file", "place_line", "raw_caller", "raw_caller_above"]


def made[W: Warning](message: own[str | Warning], category: type[W]) -> Warning:
    if isinstance(message, str):
        return W(message)
    return message


def place_file(at: Raw[int]) -> str: ...


def place_line(at: Raw[int]) -> int: ...


def raw_caller() -> Raw[int]: ...


def raw_caller_above() -> Raw[int]: ...
