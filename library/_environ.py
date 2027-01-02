from collections.abc import Iterator
from typing import Self

from typethon import own

from _putenv import drop_variable, put_variable

__all__ = ["Environ", "environ"]


def env_all() -> str: ...


def env_has(name: str) -> bool: ...


def env_get(name: str) -> str: ...


def known(name: str) -> bool:
    return bool(name) and "\0" not in name and "=" not in name[1:] and env_has(name)


@handle
class Environ(MutableMappingParts[str, str]):
    def __getitem__(self, key: str) -> str:
        if not known(key):
            raise KeyError(key)
        return env_get(key)

    def __setitem__(self, key: str, value: str) -> None:
        if "\0" in key or "\0" in value:
            raise ValueError("embedded null byte")
        if "=" in key:
            raise ValueError("illegal environment variable name")
        put_variable(key, value)

    def __delitem__(self, key: str) -> None:
        if not known(key):
            raise KeyError(key)
        drop_variable(key)

    def __contains__(self, key: str) -> bool:
        return known(key)

    def __len__(self) -> int:
        return len(self.copy())

    def __iter__(self) -> Iterator[str]:
        yield from [key for key in self.copy()]

    def __repr__(self) -> str:
        inside = ", ".join([f"{key!r}: {value!r}" for key, value in self.copy().items()])
        return f"environ({{{inside}}})"

    def copy(self) -> dict[str, str]:
        found: dict[str, str] = {}
        for entry in env_all().split("\0"):
            at = entry.find("=", 1)
            if at > 0 and entry[:at] not in found:
                found[entry[:at]] = entry[at + 1 :]
        return found

    def keys(self) -> Iterator[str]:
        yield from [key for key in self.copy()]

    def values(self) -> Iterator[str]:
        yield from [value for value in self.copy().values()]

    def items(self) -> Iterator[tuple[str, str]]:
        yield from [(key, value) for key, value in self.copy().items()]

    def get__1(self, key: str) -> str | None:
        return env_get(key) if known(key) else None

    def get__2[D](self, key: str, default: own[D]) -> str | D:
        return env_get(key) if known(key) else default

    def setdefault(self, key: str, value: str) -> str:
        if not known(key):
            self[key] = value
        return self[key]

    def pop__1(self, key: str) -> str:
        value = self[key]
        del self[key]
        return value

    def pop__2[D](self, key: str, default: own[D]) -> str | D:
        if not known(key):
            return default
        return self.pop(key)

    def pop__none(self, key: str) -> str | None:
        return self.pop(key) if known(key) else None

    def popitem(self) -> tuple[str, str]:
        for key in self.copy():
            return key, self.pop(key)
        raise KeyError

    def update_table(self, items: dict[str, str]) -> None:
        for key, value in items.items():
            self[key] = value

    def update_same(self, items: Self) -> None:
        self.update(items.copy())

    def update_rows(self, items: list[tuple[str, str]]) -> None:
        for key, value in items:
            self[key] = value

    def clear(self) -> None:
        for key in self.copy():
            del self[key]


environ: Environ = Environ()
