import ast

from typethon.libraries.pprint.nodes import NodeBuilder, function_named
from typethon.middle.library import Forms, Library, Site, defined_in
from typethon.middle.types import Mode, Type
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import is_none
from typethon.syntax.new_nodes import called_method

MODULE = "pprint"
STREAM = "stream"
STREAM_AT = {"pprint": 1, "pp": 1, "PrettyPrinter": 3}
HELPERS = (
    "any_node",
    "bytes_node",
    "class_node",
    "counter_node",
    "deque_node",
    "dict_node",
    "enum_dict_node",
    "frozenset_node",
    "kept",
    "leaf_node",
    "list_node",
    "number_node",
    "optional_node",
    "ordered_node",
    "part_of",
    "relabeled",
    "set_node",
    "text_node",
    "tuple_node",
    "varied_node",
)


def taken_stream(node: ast.Call, at: int) -> ast.expr | None:
    given = node.args[at] if len(node.args) > at else None
    node.args = [a for a in node.args if a is not given]
    named = next((k for k in node.keywords if k.arg == STREAM), None)
    node.keywords = [k for k in node.keywords if k is not named]
    found = named.value if given is None and named is not None else given
    return None if found is None or is_none(found) else found


class PprintForms(Forms):
    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        at = STREAM_AT.get(name)
        stream = None if at is None else taken_stream(node, at)
        if stream is None:
            return None
        if name == "PrettyPrinter":
            advice = '`f.write(printer.pformat(x) + "\\n")` writes to a file'
            return self.program.refused(node, f"a `PrettyPrinter` here prints to standard output only; {advice}")
        if name == "pp" and all(k.arg != "sort_dicts" for k in node.keywords):
            node.keywords.append(placed(ast.keyword("sort_dicts", placed(ast.Constant(False), node)), node))
        node.func = self.program.definition(node.func, (MODULE, "pformat"))
        line = placed(ast.BinOp(node, ast.Add(), placed(ast.Constant("\n"), node)), node)
        return self.program.visit(called_method(stream, "write", [line], node))


def pprint_node(site: Site, e: ast.Call, expected: Type | None) -> Type:
    value, sort, *helpers = e.args
    names = dict(zip(HELPERS, map(function_named, helpers), strict=True))
    built = NodeBuilder(site, e, names, sort).node(value, site.expr(value, None, Mode.READ))
    return site.call_instead(e, names["kept"], [built], [])


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    forms=PprintForms,
    functions={"$native_pprint_node": pprint_node},
)
