ASYNC_SOURCE = "$ai"
UNFINISHED = "$unfinished"
INIT = "__module_values__"
UNKNOWN = "$unknown"
LOCALS = ".<locals>."
LAMBDA = "<lambda>"


def nested(parent: str, name: str) -> str:
    return parent + LOCALS + name


def starts(name: str) -> bool:
    return name.startswith(INIT)


def shown_name(name: str) -> str:
    last = name.rpartition(LOCALS)[2] or name
    return last[:1] + last[1:].partition("$")[0]


FIELD_LOCAL = "self."
KEY_LOCAL = "$k"


def field_local(name: str) -> str:
    return FIELD_LOCAL + name


SUPER = "$"
CLASS_METHOD = "class_method"


def inherited(name: str, base: str) -> str:
    return f"{name}{SUPER}{base}"


def given_name(name: str) -> str:
    return f"{name}{SUPER}given"


def public(name: str) -> bool:
    method = name.rpartition(".")[2]
    plain = LOCALS not in name and "(" not in name and "[" not in name and not name.startswith("$")
    return plain and not method.startswith("_") and SUPER not in method
