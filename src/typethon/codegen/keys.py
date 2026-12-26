from typethon.codegen.c_definitions import defined_name
from typethon.codegen.c_names import ctype, mangle, printed_name, shown_apart
from typethon.codegen.shown import raise_shown, repr_item
from typethon.codegen.values import passed, variants
from typethon.middle.types import (
    BOOL,
    INT,
    TEXTS,
    ClassT,
    DictT,
    EnumT,
    FrozenSetT,
    OpaqueT,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    hashable,
    is_copy,
)

HashedT = TupleT | VarTupleT | FrozenSetT | OptT | UnionT | OpaqueT | ClassT
NONE_HASH = 0xFCA86420


def hashed_apart(t: Type) -> bool:
    return isinstance(t, EnumT | OpaqueT | ClassT)


def scalar_hash(t: Type, value: str, out: str) -> str | None:
    if t == INT:
        return f"{out} = tt_pyhash_int({value});"
    if t == BOOL:
        return f"{out} = {value};"
    return f"{out} = tt_pyhash_{mangle(t)}(&{value});" if hashed_apart(t) else None


def python_hash(t: Type, value: str, out: str, depth: int = 0) -> str:
    plain = scalar_hash(t, value, out)
    if plain is not None:
        return plain
    if t in TEXTS:
        return f"{out} = (int64_t)tt_hash_{mangle(t)}(&{value});"
    if isinstance(t, UnionT):
        return variants(t, lambda e, name: python_hash(e, f"{value}.{name}", out, depth + 1), f"{value}.tag")
    if isinstance(t, OptT):
        held = python_hash(t.inner, f"{value}.val", out, depth + 1)
        return f"if ({value}.has) {{ {held} }} else {out} = {NONE_HASH}LL;"
    acc, lane = f"acc{depth}", f"lane{depth}"

    def mixed(e: Type, item: str) -> str:
        return (
            f"{{ int64_t {lane}; {python_hash(e, item, lane, depth + 1)} "
            f"{acc} += (uint64_t){lane} * 14029467366897019727ULL; {acc} = ({acc} << 31) | ({acc} >> 33); "
            f"{acc} *= 11400714785074694791ULL; }}"
        )

    if isinstance(t, FrozenSetT):
        return frozenset_hash(value, out, depth)
    if isinstance(t, VarTupleT):
        i = f"i{depth}"
        lanes = f"for (int64_t {i} = 0; {i} < {value}.len; {i}++) {mixed(t.elem, f'{value}.data[{i}]')}"
        count = f"(uint64_t){value}.len"
    else:
        assert isinstance(t, TupleT)
        lanes = " ".join(mixed(e, f"{value}.f{i}") for i, e in enumerate(t.elems))
        count = f"{len(t.elems)}ULL"
    return (
        f"{{ uint64_t {acc} = 2870177450012600261ULL; {lanes} "
        f"{acc} += {count} ^ (2870177450012600261ULL ^ 3527539ULL); "
        f"{out} = {acc} == UINT64_MAX ? 1546275796 : (int64_t){acc}; }}"
    )


def frozenset_hash(value: str, out: str, depth: int) -> str:
    acc, j, x = f"acc{depth}", f"j{depth}", f"x{depth}"
    return (
        f"{{ uint64_t {acc} = 0; for (int64_t {j} = 0; {j} < {value}.keys.len; {j}++) if ({value}.live[{j}] == 1) "
        f"{{ uint64_t {x} = (uint64_t){value}.hashes[{j}]; "
        f"{acc} ^= (({x} ^ 89869747ULL) ^ ({x} << 16)) * 3644798167ULL; }} "
        f"{acc} ^= ((uint64_t){value}.used + 1) * 1927868237ULL; {acc} ^= ({acc} >> 11) ^ ({acc} >> 25); "
        f"{acc} = {acc} * 69069ULL + 907133923ULL; {out} = {acc} == UINT64_MAX ? 590923713 : (int64_t){acc}; }}"
    )


def key_shown(shown: str, after: str = "") -> str:
    return raise_shown("TT_KEY_ERROR", shown, f"tt_raised.key = TT_TUPLE_KEY; {after}")


def key_error(t: Type, kptr: str) -> str:
    k = f"(*{kptr})"

    def raised(e: Type, name: str) -> str:
        return f"tt_key_error_{printed_name(e)}({'' if is_copy(e) else '&'}{k}.{name}, line);"

    if isinstance(t, OptT):
        missing = key_shown('tt_out_text("None");')
        return f"if ({k}.has) {{ {raised(t.inner, 'val')} }} else {{ {missing} }}"
    if not isinstance(t, UnionT):
        return key_shown(repr_item(t, kptr), f"TT_GIVE_KEY(tt_key_error_{printed_name(t)}, {kptr});")
    return variants(t, raised, f"{k}.tag")


def key_raiser(t: Type) -> str:
    karg, kptr = passed(t, "k")
    return (
        f"static void tt_key_error_{printed_name(t)}({karg}, int line) "
        f"{{ if (tt_unwinding) return; {key_error(t, kptr)} }}"
    )


def raised_apart(t: Type, made: list[str]) -> list[str]:
    if isinstance(t, DictT | SetT):
        key = t.key if isinstance(t, DictT) else t.elem
        known = {f"tt_{name}_{mangle(t)}": f"tt_{name}_{printed_name(t)}" for name in ("index", "dpop", "remove")}
        renamed = [
            d.replace(f" {name}(", f" {known[name]}(", 1).replace(
                f"tt_key_error_{mangle(key)}(", f"tt_key_error_{printed_name(key)}("
            )
            for d in made
            if (name := defined_name(d)) in known
        ]
        return renamed if shown_apart(key) else []
    return [key_raiser(t)] if hashable(t) else []


def key_functions(t: HashedT) -> list[str]:
    m, ct = mangle(t), ctype(t)
    own = f"static int64_t tt_pyhash_{m}({ct} *k) {{ int64_t h; {python_hash(t, '(*k)', 'h')} return h; }}"
    return [
        *([] if hashed_apart(t) else [own]),
        f"static uint64_t tt_hash_{m}({ct} *k) {{ return tt_mix((uint64_t)tt_pyhash_{m}(k)); }}",
        *([] if shown_apart(t) else [key_raiser(t)]),
    ]
