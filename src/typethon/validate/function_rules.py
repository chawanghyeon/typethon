import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    FILE_START,
    Applicability,
    Diagnostics,
    Fix,
    error_at,
    error_in,
    help_only,
    span_of,
    written_result,
)
from typethon.middle.special import UPDATING
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import is_none, named
from typethon.syntax.names import names_of, read_as
from typethon.syntax.scopes import own_parameters
from typethon.syntax.walk import Transformer, own_nodes, walk
from typethon.validate.class_shape import CONTEXT_METHODS, methods_of
from typethon.validate.entry_guard import MAIN_SHAPE, guard_wrapped
from typethon.validate.generator_types import yields
from typethon.validate.module import Module
from typethon.validate.syntax import nested_functions
from typethon.validate.type_names import is_generic

GLOBALS = "globals"
UNWRITTEN = "unwritten"
GENERATOR = "a generator is annotated `Iterator[T]`, with the type it yields"
DECORATED = "its decorator takes the type from the annotation"
ENTER = "a `with` reads the type of `__enter__` from its annotation"
SUBCLASSES = "each subclass overrides it with the same signature"
NEXT = "a loop reads the type of its items from it"
GENERIC = "its copies for each type need the type written"


def keeps_inferring(node: ast.FunctionDef) -> bool:
    return len(node.decorator_list) == 1 and named(node.decorator_list[0], ("staticmethod", "classmethod", "property"))


def leaves_open(node: ast.FunctionDef, module: Module, owner: ast.ClassDef | None) -> bool:
    markers = module.markers
    return owner is not None and (owner.name in markers.protocols or node.name in markers.abstract.get(owner.name, ()))


UPDATED = "an augmented assignment keeps the object it returns"


def return_reason(node: ast.FunctionDef, module: Module, owner: ast.ClassDef | None) -> str | None:
    generic_class = owner is not None and owner.name in module.generic_classes
    checks = [
        (owner is not None and node.name in UPDATING.values(), UPDATED),
        (bool(node.decorator_list) and not keeps_inferring(node), DECORATED),
        (owner is not None and node.name in CONTEXT_METHODS, ENTER),
        (owner is not None and node.name == "__next__", NEXT),
        (leaves_open(node, module, owner), SUBCLASSES),
        (generic_class or is_generic(node, module.type_vars), GENERIC),
    ]
    return next((reason for found, reason in checks if found), None)


def made_none(node: ast.FunctionDef, owner: ast.ClassDef | None, top: bool) -> bool:
    entry = (owner is not None and node.name == "__init__") or (owner is None and top and node.name == "main")
    return entry and not yields(node)


def values_returned(node: ast.FunctionDef) -> list[ast.expr]:
    return [n.value for n in own_nodes(node) if isinstance(n, ast.Return) and n.value is not None]


def written_return(node: ast.FunctionDef) -> Fix:
    receiver, given = [a.arg for a in node.args.args[:1]], values_returned(node)
    giving = node.name in (*CONTEXT_METHODS, *UPDATING.values())
    if not giving or not given or not all(named(value, receiver) for value in given):
        return help_only("write the type it returns after the parameters")
    return Fix("write `-> Self`", Applicability.SAFE, (written_result(node, "Self"),), (("typing", "Self"),))


def reject_result(node: ast.FunctionDef, module: Module, errors: Diagnostics) -> None:
    given = [value for value in values_returned(node) if not is_none(value)]
    if module.guard and node.name == "main" and given:
        fix = guard_wrapped(errors.text_at(node), span_of(node).file, module.libraries.runner)
        raise error_at(given[0], Code.INVALID_ENTRY_POINT, MAIN_SHAPE, fix)


def settle_return(node: ast.FunctionDef, module: Module, owner: ast.ClassDef | None, top: bool) -> None:
    reason = return_reason(node, module, owner)
    left_out = reason in (DECORATED, ENTER, GENERIC) and not values_returned(node) and not yields(node)
    if left_out or made_none(node, owner, top):
        node.returns = placed(ast.Constant(None), node)
        vars(node)[UNWRITTEN] = True
        return
    for n in own_nodes(node) if reason is None and not yields(node) else []:
        if isinstance(n, ast.Return) and n.value is None:
            n.value = placed(ast.Constant(None), n)
    if reason is not None:
        like = "Self" if reason == UPDATED else "None"
        raise error_at(
            node,
            Code.MISSING_ANNOTATION,
            f"function `{node.name}` needs a return annotation like `-> {like}`: {reason}",
            written_return(node),
        )


def functions_of(module: Module) -> list[tuple[ast.FunctionDef, ast.ClassDef | None, bool]]:
    owners = {id(m): c for c in module.classes for m in methods_of([c])}
    top = [*module.funcs, *methods_of(module.classes)]
    nested = [n for f in top for n in nested_functions(f)]
    return [(f, owners.get(id(f)), f in module.funcs) for f in [*top, *nested]]


def gives_none(node: ast.FunctionDef) -> bool:
    return UNWRITTEN in vars(node)


def declared_names(func: ast.FunctionDef | ast.AsyncFunctionDef) -> dict[str, ast.Global]:
    return {name: n for n in own_nodes(func) if isinstance(n, ast.Global) for name in n.names}


def plain_change(use: ast.Name, assigned: set[int]) -> bool:
    return isinstance(use.ctx, ast.Load) or (isinstance(use.ctx, ast.Store) and id(use) in assigned)


def assigned_directly(nodes: list[ast.AST]) -> set[int]:
    assigns = {id(t) for n in nodes if isinstance(n, ast.Assign) for t in n.targets}
    return assigns | {id(n.target) for n in nodes if isinstance(n, ast.AugAssign)}


def rebinds(uses: list[ast.Name]) -> bool:
    return any(not isinstance(use.ctx, ast.Load) for use in uses)


def read_by_nested(func: ast.FunctionDef, name: str) -> bool:
    scopes = [*nested_functions(func), *(n for n in walk(func) if isinstance(n, ast.Lambda))]
    return any(names_of([scope], name) for scope in scopes)


def global_problem(func: ast.FunctionDef, name: str, at: ast.Global, module: Module) -> str | None:
    uses = read_as(own_nodes(func), name)
    assigned = assigned_directly(own_nodes(func))
    problems = [
        (name not in module.values, f"`{name}` is not a module value: assign it at the top level, as `{name} = ...`"),
        (name in {a.arg for a in own_parameters(func.args)}, f"`{name}` is a parameter and also `global`"),
        (
            not all(plain_change(u, assigned) for u in uses),
            f"a `global` name changes only by `{name} = value` or `{name} += value`",
        ),
        (
            rebinds(uses) and read_by_nested(func, name),
            f"a nested function or lambda cannot use `{name}`, which this function rebinds",
        ),
    ]
    return next((text for found, text in problems if found), None)


def check_global_order(tree: ast.Module, errors: Diagnostics) -> None:
    nodes = list(walk(tree))
    if not any(isinstance(n, ast.Global) for n in nodes):
        return
    for func in nodes:
        if isinstance(func, ast.FunctionDef | ast.AsyncFunctionDef):
            body = [n for s in func.body for n in (s, *own_nodes(s))]
            for name, at in declared_names(func).items():
                if any(use.lineno < at.lineno for use in read_as(body, name)):
                    message = f"`{name}` is used before its `global` statement"
                    errors.record(error_at(at, Code.UNSUPPORTED_SYNTAX, message, help_only("move it to the top")))


class GlobalsToPass(Transformer):
    def visit_Global(self, node: ast.Global) -> ast.stmt:
        return placed(ast.Pass(), node)


def validate_globals(module: Module, errors: Diagnostics) -> None:
    for func, owner, top in functions_of(module):
        declared = declared_names(func)
        if declared and not top and owner is None:
            with errors.within():
                raise error_at(
                    next(iter(declared.values())),
                    Code.UNSUPPORTED_SYNTAX,
                    "`global` is written in a top-level function or a method",
                )
        elif declared:
            for name, at in declared.items():
                with errors.within():
                    problem = global_problem(func, name, at, module)
                    if problem is not None:
                        raise error_at(at, Code.UNSUPPORTED_SYNTAX, problem)
            GlobalsToPass().visit(func)
            declare_global(func, frozenset(declared))


def does_nothing(module: Module, errors: Diagnostics) -> bool:
    made = any(f.name == "main" or f.name.startswith("$") for f in module.funcs)
    return module.executable and not module.guard and not module.setup and not made and not errors.gone


def check_function_rules(module: Module, errors: Diagnostics) -> None:
    if does_nothing(module, errors):
        with errors.within():
            raise error_in(FILE_START, Code.INVALID_ENTRY_POINT, "the program does nothing: it has no `main` to run")
    for func, owner, top in functions_of(module):
        if func.returns is None:
            with errors.within():
                if top:
                    reject_result(func, module, errors)
                settle_return(func, module, owner, top)
    validate_globals(module, errors)
    module.settle(errors)


def declare_global(func: ast.FunctionDef, names: frozenset[str]) -> None:
    vars(func)[GLOBALS] = declared_global(func) | names


def declared_global(func: ast.FunctionDef) -> frozenset[str]:
    found = vars(func).get(GLOBALS)
    return found if isinstance(found, frozenset) else frozenset()
