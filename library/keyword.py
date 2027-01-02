kwlist: list[str] = (
    "False None True and as assert async await break class continue def del elif else except finally for from global "
    "if import in is lambda nonlocal not or pass raise return try while with yield"
).split()


def iskeyword(s: str) -> bool:
    return s in kwlist


softkwlist: list[str] = ["_", "case", "match", "type"]


def issoftkeyword(s: str) -> bool:
    return s in softkwlist


__all__ = ["iskeyword", "issoftkeyword", "kwlist", "softkwlist"]
