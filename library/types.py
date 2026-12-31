__all__ = ["TracebackType"]
__lacks__ = {
    "NoneType": "write `None` in an annotation, and test `x is None` beside any `isinstance`",
    "MappingProxyType": "keep the dict itself; a parameter written `Mapping[K, V]` or `dict[K, V]` is read-only already",
    "SimpleNamespace": "its fields have no types; write a `@dataclass` that names them",
}


class TracebackType:
    pass
