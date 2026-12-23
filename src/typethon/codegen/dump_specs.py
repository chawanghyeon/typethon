from collections.abc import Sequence

from typethon.codegen.intrinsics import c_string
from typethon.middle.web_model import DumpNode, DumpSpec

TYPES = """
typedef struct tt_dump_node tt_dump_node;
typedef struct { const char *name; int64_t len; const tt_dump_node *sub; } tt_dump_entry;
struct tt_dump_node { const tt_dump_entry *entries; int64_t count; };
static const tt_dump_node *tt_dump_inc, *tt_dump_exc;
"""
FUNCTIONS = """
static const tt_dump_entry *tt_dump_find(const tt_dump_node *n, const char *name, int64_t len) {
    for (int64_t i = 0; i < n->count; i++)
        if (n->entries[i].len == len && memcmp(n->entries[i].name, name, (size_t)len) == 0) return &n->entries[i];
    return NULL;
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

static void tt_dump_unwrap(const tt_dump_node **n) {
    const tt_dump_entry *each;
    while (*n && (each = tt_dump_find(*n, "__all__", 7))) *n = each->sub;
}

static void tt_dump_enter(void) {
    tt_dump_unwrap(&tt_dump_inc);
    tt_dump_unwrap(&tt_dump_exc);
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
