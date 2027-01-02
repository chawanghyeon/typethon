__all__ = [
    "AsyncGenerator",
    "AsyncIterator",
    "Awaitable",
    "Callable",
    "Coroutine",
    "Generator",
    "Iterable",
    "Iterator",
    "Mapping",
    "MutableMapping",
    "MutableSequence",
    "MutableSet",
    "Sequence",
    "Set",
]
__lacks__ = {
    "Collection": "write the `list[T]`, `set[T]` or `dict[K, V]` the function takes",
    "Hashable": "write the type the key has",
}
