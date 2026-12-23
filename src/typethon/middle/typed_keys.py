from dataclasses import dataclass

MAX_KEYS = 15
ORDER = "_ttd_order"
PREFIX = "_ttd_"
KEYED = "typed_key"
GET, GET_OR, POP, POP_OR, PUT, DEL = "_ttd_get_", "_ttd_get_or_", "_ttd_pop_", "_ttd_pop_or_", "_ttd_put_", "_ttd_del_"
KEYS, VALUES, ITEMS, COPY, UPDATE = "_ttd_keys", "_ttd_values", "_ttd_items", "_ttd_copy", "_ttd_update"
SET = "_ttd_set_"
METHODS = ("get", "pop", "keys", "values", "items", "copy", "update", "setdefault", "clear", "popitem")
REFUSED_METHODS = {
    "setdefault": "adds a key that its own type may not have",
    "clear": "would remove the required keys",
    "popitem": "would remove a key whatever its type says",
}


@dataclass(frozen=True)
class TypedKey:
    name: str
    digit: int
    required: bool
    readonly: bool
    plain: bool


@dataclass(frozen=True)
class TypedDecl:
    name: str
    keys: tuple[TypedKey, ...]

    def get(self, name: str) -> TypedKey | None:
        return next((k for k in self.keys if k.name == name), None)

    def names(self) -> str:
        return ", ".join(f"`{k.name}`" for k in self.keys)

    @property
    def plain(self) -> bool:
        return all(k.plain for k in self.keys)


def order_code(digits: list[int]) -> int:
    return sum(d << (4 * i) for i, d in enumerate(digits))
