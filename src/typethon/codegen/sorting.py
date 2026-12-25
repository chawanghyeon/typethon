from typethon.codegen.c_names import list_names, mangle
from typethon.codegen.folds import EMPTY, less_than
from typethon.codegen.headers import instantiate
from typethon.codegen.values import members
from typethon.middle.types import BOOL, FLOAT, INT, TEXTS, ClassT, ListT, TupleT, Type, ordered


def nan_test(t: Type, ptr: str) -> str | None:
    if t == FLOAT:
        return f"isnan(*{ptr})"
    if isinstance(t, TupleT):
        tests = [nan_test(e, f"&({ptr})->{name}") for e, name in members(t, {})]
        found = [x for x in tests if x is not None]
        return " || ".join(found) if found else None
    if isinstance(t, ListT) and nan_test(t.elem, "x") is not None:
        return f"tt_nan_{mangle(t)}({ptr})"
    return None


def is_direct(t: Type) -> bool:
    return t in (INT, FLOAT, BOOL)


def key_parts(t: Type) -> list[tuple[Type, str]]:
    return [(e, f".{name}") for e, name in members(t, {})] if isinstance(t, TupleT) else [(t, "")]


def levels_of(t: Type) -> list[tuple[Type, str]] | None:
    parts = key_parts(t)
    return parts if all(is_direct(e) or e in TEXTS for e, _ in parts) else None


def lead(t: Type, place: str) -> str:
    if t in TEXTS:
        return f"tt_lead_str(&{place})"
    return f"tt_lead_{'float' if t == FLOAT else 'int'}({place})"


def tie(level: int, part: str) -> str:
    a, b = f"&k->data[a->at]{part}", f"&k->data[b->at]{part}"
    return f"if (o.level == {level}) return o.desc ? tt_str_cmp({b}, {a}) < 0 : tt_str_cmp({a}, {b}) < 0;"


def whole_order(t: Type) -> dict[str, str]:
    a, b = "k->data[a->at]", "k->data[b->at]"
    before = f"return o.desc ? {less_than(t, b, a)} : {less_than(t, a, b)};"
    return {"before": before, "even": "false", "leads": "return 0;", "levels": "1"}


def order_by_levels(parts: list[tuple[Type, str]]) -> dict[str, str]:
    ties = [tie(i, part) for i, (e, part) in enumerate(parts) if e in TEXTS]
    leads = [f"if (level == {i}) return {lead(e, f'k->data[at]{part}')};" for i, (e, part) in enumerate(parts)]
    before = ["if (a->lead != b->lead) return a->lead < b->lead;", *ties, "return false;"]
    return {
        "before": "\n    ".join(before),
        "even": "true",
        "leads": "\n    ".join([*leads, "return 0;"]),
        "levels": str(len(parts)),
    }


def rank_values(t: Type) -> dict[str, str]:
    parts = levels_of(t)
    return whole_order(t) if parts is None else order_by_levels(parts)


def filled(sections: list[str], values: dict[str, str]) -> list[str]:
    return [text for section in sections for text in instantiate("objects/sort.h", section, values)]


def sort_functions(t: ListT, refused: str) -> list[str]:
    m, ct, e = list_names(t)
    names = {"m": m, "ct": ct, "refused": refused, "plain": f"{m}_plain"}
    ranked = {**names, "item": "tt_ranked", **rank_values(t.elem)}
    if not is_direct(t.elem):
        return filled(["sort", "ranks", "sort by rank", "sorted"], ranked)
    before = "return o.desc ? *b < *a : *a < *b;"
    plain = {**names, "m": names["plain"], "item": e, "before": before, "even": "true"}
    return filled(["sort"], plain) + filled(["sort", "ranks", "numbers", "sorted"], ranked)


def refusal(t: ListT, test: str) -> str:
    m, ct, _ = list_names(t)
    message = '"a sort key is nan, which has no order"'
    return (
        f"static bool tt_nan_{m}({ct} *k) {{ for (int64_t i = 0; i < k->len; i++) if ({test}) return true; "
        f"return false; }}\nstatic bool tt_refused_{m}({ct} *k, int line) {{ if (!tt_nan_{m}(k)) return false; "
        f"tt_raise(TT_VALUE_ERROR, {message}, line); return true; }}"
    )


def best_at(t: ListT, name: str, better: str) -> str:
    m, ct, _ = list_names(t)
    return (
        f"static int64_t tt_{name}_at_{m}({ct} *k, int line) {{ if (k->len == 0) {{ "
        f'tt_raise(TT_VALUE_ERROR, "{name}() {EMPTY}", line); return -1; }} '
        f"int64_t b = 0; for (int64_t i = 1; i < k->len; i++) if ({better}) b = i; return b; }}"
    )


def order_by_functions(t: ListT, lesser: frozenset[str]) -> list[str]:
    if not (ordered(t.elem) or (isinstance(t.elem, ClassT) and t.elem.name in lesser)):
        return []
    nan = nan_test(t.elem, "&k->data[i]")
    refused = "false" if nan is None else f"tt_refused_{mangle(t)}(k, line)"
    return [
        *([] if nan is None else refusal(t, nan).split("\n")),
        *sort_functions(t, refused),
        best_at(t, "max", less_than(t.elem, "k->data[b]", "k->data[i]")),
        best_at(t, "min", less_than(t.elem, "k->data[i]", "k->data[b]")),
    ]
