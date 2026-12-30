from collections.abc import Sequence
from dataclasses import dataclass

from typethon.codegen.intrinsics import c_string


@dataclass(frozen=True)
class DumpEntry:
    name: str
    sub: "DumpNode | None" = None


@dataclass(frozen=True)
class DumpNode:
    entries: tuple[DumpEntry, ...]


@dataclass(frozen=True)
class DumpSpec:
    include: DumpNode | None = None
    exclude: DumpNode | None = None


FILTERS_HELD = "const tt_dump_node *inc0 = tt_dump_inc, *exc0 = tt_dump_exc;"
FILTERS_NONE = "tt_dump_inc = tt_dump_exc = NULL;"
FILTERS_BACK = "tt_dump_inc = inc0; tt_dump_exc = exc0;"
TYPES = """
typedef struct { const char *name; int64_t len; const tt_dump_node *sub; } tt_dump_entry;
struct tt_dump_node { const tt_dump_entry *entries; int64_t count; };
"""
FUNCTIONS = """
static const tt_dump_entry *tt_dump_find(const tt_dump_node *n, const char *name, int64_t len) {
    const tt_dump_entry *every = NULL;
    for (int64_t i = 0; i < n->count; i++) {
        const tt_dump_entry *entry = &n->entries[i];
        if (entry->len == len && (len == 0 || memcmp(entry->name, name, (size_t)len) == 0)) return entry;
        if (entry->len == 7 && memcmp(entry->name, "__all__", 7) == 0) every = entry;
    }
    return every;
}

static bool tt_dump_step(const char *name, int64_t len) {
    if (tt_dump_inc) {
        const tt_dump_entry *found = tt_dump_find(tt_dump_inc, name, len);
        if (!found) return false;
        tt_dump_inc = found->sub;
    }
    if (tt_dump_exc) {
        const tt_dump_entry *found = tt_dump_find(tt_dump_exc, name, len);
        if (found && !found->sub) return false;
        tt_dump_exc = found ? found->sub : NULL;
    }
    return true;
}

static void tt_dump_json(tt_text *out, const tt_json *n) {
    const tt_dump_node *inc = tt_dump_inc, *exc = tt_dump_exc;
    bool list = n->kind == TT_JSON_LIST, first = true;
    if ((!inc && !exc) || (!list && n->kind != TT_JSON_OBJECT)) {
        tt_json_put_as(out, n, tt_json_python_floats, false);
        return;
    }
    tt_json_puts(out, list ? "[" : "{");
    for (int64_t i = 0; i < n->len; i++) {
        tt_json name = list ? (tt_json){.ptr = "__all__", .len = 7} : tt_json_name(n, i), item = tt_json_at(n, i);
        bool shown = tt_dump_step(name.ptr, name.len);
        if (shown && !first) tt_json_puts(out, ",");
        if (shown && !list) tt_json_put_name(out, &name, tt_json_python_floats, false);
        if (shown && !list) tt_json_puts(out, ":");
        if (shown) tt_dump_json(out, &item);
        first = first && !shown;
        tt_dump_inc = inc;
        tt_dump_exc = exc;
    }
    tt_json_puts(out, list ? "]" : "}");
}

static void tt_dump_raw(tt_text *out, const tt_JsonTree *tree) {
    tt_json n = tt_any_seen(tree);
    tt_dump_json(out, &n);
}
"""


def node_c(node: DumpNode, defs: list[str]) -> str:
    entries: list[str] = []
    for entry in node.entries:
        sub = "NULL" if entry.sub is None else f"&{node_c(entry.sub, defs)}"
        text, n = c_string(entry.name)
        entries.append(f"{{{text}, {n}, {sub}}}")
    name = f"tt_dump_node_{len(defs) // 2}"
    defs.append(f"static const tt_dump_entry {name}_entries[] = {{{', '.join(entries)}}};")
    defs.append(f"static const tt_dump_node {name} = {{{name}_entries, {len(entries)}}};")
    return name


def pointer(node: DumpNode | None, defs: list[str]) -> str:
    return "NULL" if node is None else f"&{node_c(node, defs)}"


def table(specs: Sequence[DumpSpec], defs: list[str]) -> str:
    rows = ["{NULL, NULL}"]
    for spec in specs:
        rows.append(f"{{{pointer(spec.include, defs)}, {pointer(spec.exclude, defs)}}}")
    return f"static const struct {{ const tt_dump_node *inc, *exc; }} tt_dump_specs[] = {{{', '.join(rows)}}};"


def selector() -> str:
    body = "tt_dump_inc = tt_dump_specs[id].inc; tt_dump_exc = tt_dump_specs[id].exc;"
    return f"static void tt_dump_select(int64_t id) {{ {body} }}"


def definitions(specs: Sequence[DumpSpec]) -> list[str]:
    if not specs:
        return []
    defs: list[str] = []
    rows = table(specs, defs)
    return [TYPES, *defs, rows, FUNCTIONS, selector()]
