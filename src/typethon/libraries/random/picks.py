import ast

from typethon.lowering.unpacking import length_of
from typethon.middle.library import Lowering, Twins, member_call
from typethon.syntax.arguments import Mismatch, Parameters, bind
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name, starred
from typethon.syntax.comprehensions import each_of
from typethon.syntax.expressions import string_literal
from typethon.syntax.import_forms import member_path, module_named
from typethon.syntax.new_nodes import as_list, called, indexed, loaded
from typethon.syntax.walk import Transformer, copied


def pure_path(e: ast.expr) -> bool:
    if isinstance(e, ast.Name) or string_literal(e) is not None:
        return True
    if isinstance(e, ast.Attribute):
        return pure_path(e.value)
    return isinstance(e, ast.Subscript) and isinstance(e.slice, ast.Constant) and pure_path(e.value)


def repeatable(e: ast.expr) -> bool:
    return pure_path(e) or (isinstance(e, ast.List) and all(isinstance(item, ast.Constant) for item in e.elts))


def bound_arguments(node: ast.Call, names: tuple[str, ...], limit: int) -> dict[str, ast.expr] | None:
    found = bind(node, Parameters(names, limit))
    return None if isinstance(found, Mismatch) or starred(node.args) else found.given


def random_call(name: str, args: list[ast.expr], node: ast.AST) -> ast.Call:
    return member_call(module_named("random", node), name, args, node)


def pick_choice(node: ast.Call, twins: Twins) -> ast.expr | None:
    found = bound_arguments(node, ("seq",), 1)
    if found is None or "seq" not in found:
        return None
    if called_name(found["seq"]) == "range":
        return random_call("choice", [listed(found["seq"], node)], node)
    if not pure_path(found["seq"]):
        return None
    counted = length_of(found["seq"], node)
    picked = indexed(found["seq"], random_call("$choose", [counted], node), node)
    twins[picked] = [(picked.value, *counted.args)]
    return picked


def pick_sample(node: ast.Call, twins: Twins) -> ast.expr | None:
    found = bound_arguments(node, ("population", "k"), 2)
    if found is None or len(found) != 2:
        return None
    seq = found["population"]
    if called_name(seq) == "range":
        return random_call("sample", [listed(seq, node), found["k"]], node)
    if not pure_path(seq):
        return None
    counted, item = length_of(seq, node), indexed(seq, loaded("$pick", node), node)
    span = called("range", [counted], node)
    positions = placed(ast.ListComp(loaded("$position", node), [each_of("$position", span, node)]), node)
    drawn = random_call("sample", [positions, found["k"]], node)
    picked = placed(ast.ListComp(item, [each_of("$pick", drawn, node)]), node)
    twins[picked] = [(item.value, *counted.args)]
    return picked


def listed(e: ast.expr, node: ast.AST) -> ast.expr:
    if isinstance(e, ast.Tuple):
        return as_list(e)
    return called("list", [e], node) if called_name(e) == "range" else e


def pick_choices(node: ast.Call, twins: Twins) -> ast.expr | None:
    found = bound_arguments(node, ("population", "weights", "k"), 2)
    if found is None or "population" not in found:
        return None
    given, weights = found["population"], found.get("weights")
    seq = given if pure_path(given) else loaded("$whole", node)
    if isinstance(weights, ast.Constant) and weights.value is None:
        weights = None
    if weights is not None and not repeatable(weights):
        return None
    counted, count = length_of(seq, node), found.get("k", placed(ast.Constant(1), node))
    same: list[tuple[ast.expr, ...]] = []
    if weights is None:
        scaled = ast.BinOp(random_call("random", [], node), ast.Mult(), counted)
        index: ast.expr = placed(ast.Call(loaded("int", node), [placed(scaled, node)], []), node)
    else:
        index = random_call("$weighted", [copied(weights)], node)
        count = random_call("$draws", [counted, copied(weights), count], node)
        same = [(index.args[0], count.args[1])]
    span = called("range", [count], node)
    item = indexed(seq, index, node)
    once = placed(ast.List([listed(given, node)], ast.Load()), node)
    whole = [] if seq is given else [each_of("$whole", once, node)]
    picked = placed(ast.ListComp(item, [*whole, each_of("$draw", span, node)]), node)
    twins[picked] = [(item.value, *counted.args), *same]
    return picked


PICKS = {"random.choice": pick_choice, "random.sample": pick_sample, "random.choices": pick_choices}


class Picks(Transformer):
    def __init__(self, twins: Twins) -> None:
        self.twins = twins

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        pick = PICKS.get(member_path(node.func))
        return (None if pick is None else pick(node, self.twins)) or node


def lower(given: Lowering) -> Picks:
    return Picks(given.twins)
