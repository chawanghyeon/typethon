import ast
import builtins
import re
from dataclasses import replace
from typing import Protocol

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    LOST_TYPE,
    PLAIN_WORD,
    Applicability,
    CompileError,
    Diagnostics,
    Edit,
    Fix,
    Span,
    error_at,
    help_only,
    inside_library,
    line_before,
    of_file,
    replaced,
    span_of,
    top_of,
    written_after,
    written_result,
)
from typethon.diagnostics.load_order import SCRIPT
from typethon.middle.function_names import shown_name
from typethon.middle.program import Class, Func, Param, ParamKind
from typethon.middle.special import CHANGING, SPECIAL, family
from typethon.middle.types import (
    JSON_CONTAINERS,
    JSONV,
    NONE,
    BoxFnT,
    ClosureT,
    CoroT,
    DictT,
    DynT,
    FnT,
    IterT,
    ListT,
    Mode,
    OptT,
    TaskT,
    Type,
    class_name,
    holds_loans,
    show,
)
from typethon.syntax.annotation_parts import annotation_members, present_members, subscripts, unquoted
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import gives_stream
from typethon.syntax.contracts import BORROW, INOUT, OWN, written_contract
from typethon.syntax.expressions import is_none, named
from typethon.syntax.loose_types import CONTAINERS, bare_containers, container_of, loose_annotation
from typethon.syntax.scopes import own_parameters
from typethon.syntax.statements import is_docstring
from typethon.syntax.walk import walk

DOTTED = re.compile(r"\b([a-z_][\w.]*)\.([^\W\d_]\w*)")
CHANGED = "cannot change read-only parameter `{name}`"
KEEPS = "this keeps `{name}`, which the caller only lends"
HELD_BY_ANOTHER = (
    "keep its name or its number in a list there, because one owner holds an object; only where every caller is done "
    "with the object, declare `self: own[Self]`"
)
MODULE_OF = {
    "Any": "typing",
    "Literal": "typing",
    "NoReturn": "typing",
    "TextIO": "typing",
    "BinaryIO": "typing",
    "Callable": "collections.abc",
    "Awaitable": "collections.abc",
    "Coroutine": "collections.abc",
    "Generator": "collections.abc",
    "Iterator": "collections.abc",
    "AsyncIterator": "collections.abc",
}
SAID = {
    Mode.INOUT: "declare it `inout[...]`, so the caller sees the change",
    Mode.OWN: "declare it `own[...]`, so the caller hands it over",
}


class Signatures(Protocol):
    funcs: dict[str, Func]
    classes: dict[str, Class]


def type_advice(name: str, optional: bool = False) -> str:
    return f"write its type after the name, as `{name}: TYPE{' | None' if optional else ''}`"


def nameable(t: Type) -> bool:
    return t != NONE and not holds_loans(t) and not isinstance(t, FnT | ClosureT | BoxFnT | CoroT | TaskT | IterT)


def storable(t: Type) -> bool:
    return nameable(t) or isinstance(t, BoxFnT)


def written_classes(errors: Diagnostics) -> set[str]:
    return {name for top in errors.tops.values() for name in top.classes}


def defined_elsewhere(errors: Diagnostics, name: str, file: int | None) -> str | None:
    top = top_of(errors.tops, file)
    if name in top.classes or any(local == name for _, _, local in top.names):
        return None
    homes = {other.module for other in errors.tops.values() if name in other.classes}
    return homes.pop() if len(homes) == 1 and not homes & {top.module, SCRIPT} else None


def type_fix(errors: Diagnostics, edit: Edit, what: str) -> Fix:
    edit = replace(edit, content=errors.show(edit.content))
    if LOST_TYPE in edit.content:
        return help_only("fix the type it holds first, which has an error of its own")
    message = f"write {what}: `{edit.content.strip(' =')}`"
    plain = re.sub(r"'[^']*'", "", edit.content)
    dotted = [
        (module, name) for module, name in DOTTED.findall(plain) if f"{module}.{name}" not in errors.shown.values()
    ]
    homes = {**MODULE_OF, **errors.origins, **errors.homes, **{name: module for module, name in dotted}}
    others = {name: defined_elsewhere(errors, name, edit.span.file) for name in PLAIN_WORD.findall(plain)}
    homes |= {name: module for name, module in others.items() if module is not None}
    whole = tuple((module, "") for module, name in DOTTED.findall(plain) if (module, name) not in dotted)
    short = {f"{module}.{name}": name for module, name in dotted}

    def named(text: str) -> str:
        return DOTTED.sub(lambda m: short.get(m.group(), m.group()), text)

    used = [name for name in dict.fromkeys(PLAIN_WORD.findall(named(plain))) if not hasattr(builtins, name)]
    for name in errors.inner.keys() & set(used) - homes.keys() - written_classes(errors):
        home = errors.inner[name]()
        if home is None:
            instead = "use it in the function that has it, or pass on what is read from it"
            return help_only(f"no module offers `{name}` to import; {instead}")
        homes[name] = home
    needs = (*dict.fromkeys(whole), *((homes[name], name) for name in used if name in homes))
    own = [name for _, name in needs if name in top_of(errors.tops, edit.span.file).functions]
    if own:
        message = f"rename the program's own `{own[0]}`, then write {what} with the `{own[0]}` of `{homes[own[0]]}`"
        return help_only(message)
    return Fix(message, Applicability.SAFE, (replace(edit, content=named(edit.content)),), needs)


def with_none(annotation: ast.expr) -> str:
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        return repr(f"{annotation.value} | None").replace("'", '"')
    return f"{source_text(annotation)} | None"


def in_signature(errors: Diagnostics, func: Func, t: Type) -> str:
    text = errors.show(show(t))
    return text if func.owner is None else text.replace(f"{errors.show(func.owner)}.", "")


DESCRIBE = "write what it holds, as `list[str]`, `dict[str, int]` or `Callable[[int], str]`"


def says_little(annotation: ast.expr) -> str:
    bare = bare_containers(unquoted(annotation))[0].id
    return f"is `{source_text(annotation)}`, which does not say what `{bare}` holds"


def missing_param(arg: ast.arg, fix: Fix) -> CompileError:
    loose = loose_annotation(arg)
    says = "needs a type annotation" if loose is None else says_little(loose)
    return error_at(loose or arg, Code.MISSING_ANNOTATION, f"parameter `{arg.arg}` {says}", fix)


def described(annotation: ast.expr | None, t: Type) -> Type | None:
    if annotation is None:
        return t
    held = fitted(present_members(annotation)[0], t.inner if isinstance(t, OptT) else t)
    optional = isinstance(t, OptT) or any(is_none(m) for m in annotation_members(annotation))
    return OptT(held) if optional and held is not None else held


def typed_target(errors: Diagnostics, target: ast.expr, t: Type, what: str = "the type of what it holds") -> Fix:
    loose = loose_annotation(target)
    held = described(loose, t)
    if held is None:
        return help_only(DESCRIBE)
    text = errors.show(show(held))
    return type_fix(errors, written_after(target, f": {text}") if loose is None else replaced(loose, text), what)


def missing_type(target: ast.expr, name: str, otherwise: str, fix: Fix) -> CompileError:
    loose = loose_annotation(target)
    message = otherwise if loose is None else f"{name} {says_little(loose)}"
    return error_at(loose or target, Code.MISSING_ANNOTATION, message, fix)


def fitted(written: ast.expr, t: Type) -> Type | None:
    written = unquoted(written)
    name, parts = container_of(written), subscripts(written) if isinstance(written, ast.Subscript) else []
    if t == JSONV and not parts:
        return JSON_CONTAINERS.get(name or "", t)
    if name in CONTAINERS and class_name(t) != ("function" if name == "Callable" else name):
        return None
    return fitted_parts(name, parts, t)


def fitted_parts(name: str | None, parts: list[ast.expr], t: Type) -> Type | None:
    if name == "list" and type(t) is ListT and parts:
        elem = fitted(parts[0], t.elem)
        return None if elem is None else ListT(elem)
    if name == "dict" and isinstance(t, DictT) and parts:
        value = fitted(parts[-1], t.value)
        return None if value is None else DictT(t.key, value)
    return t


def result_error(errors: Diagnostics, func: Func, t: Type) -> CompileError:
    loose, held = loose_annotation(func.node), described(loose_annotation(func.node), t)
    if held is None:
        fix = help_only(DESCRIBE)
    else:
        text = in_signature(errors, func, held)
        edit = written_result(func.node, text) if loose is None else replaced(loose, text)
        fix = type_fix(errors, edit, "the type it returns")
    return missing_result(func.node, f"function `{shown_name(func.name)}` needs a return annotation", fix)


def missing_result(node: ast.AST, message: str, fix: Fix) -> CompileError:
    loose = loose_annotation(node)
    text = message if loose is None else f"the result {says_little(loose)}"
    return error_at(loose or node, Code.MISSING_ANNOTATION, text, fix)


def around(written: ast.expr, contract: str) -> tuple[Edit, ...]:
    where = span_of(written)
    start = Span(where.line, where.col, where.line, where.col, where.file)
    return (Edit(start, f"{contract}["), written_after(written, "]"))


def wrapped(arg: ast.arg, mode: str, held: str) -> tuple[Edit, ...]:
    return (written_after(arg, f": {mode}[{held}]"),) if arg.annotation is None else around(arg.annotation, mode)


def lending_error(func: Func, part: str) -> CompileError:
    written, name = func.node.returns, shown_name(func.name)
    assert written is not None
    message = f"`{name}` returns {part}"
    fix = Fix("declare the result `borrow[...]`", Applicability.SAFE, around(written, BORROW), (("typethon", BORROW),))
    return error_at(written, Code.MOVE_OUT_OF_BORROW, message, fix)


def relatives(func: str, prog: Signatures) -> list[str]:
    owner, _, method = func.rpartition(".")
    if owner not in prog.classes:
        return [func]
    root = owner
    while (base := prog.classes[root].base) is not None and f"{base}.{method}" in prog.funcs:
        root = base
    roots = [root, *(p for p in sorted(prog.classes[owner].protocols) if f"{p}.{method}" in prog.funcs)]
    names = dict.fromkeys(name for held in roots for name in family(prog.classes, DynT(held)))
    return [f"{name}.{method}" for name in names if f"{name}.{method}" in prog.funcs]


def written_args(prog: Signatures, func: str, name: str) -> list[ast.arg]:
    nodes = [prog.funcs[related].node for related in relatives(func, prog)]
    return [arg for node in nodes for arg in own_parameters(node.args) if arg.arg == name]


def fixed_method(prog: Signatures, func: str) -> bool:
    method = func.rpartition(".")[2]
    return prog.funcs[func].owner is not None and method in SPECIAL and method not in CHANGING


def without_contract(args: list[ast.arg]) -> list[ast.arg]:
    return [arg for arg in args if arg.annotation is None or written_contract(arg.annotation)[0] is None]


def contract_edits(args: list[ast.arg], mode: Mode, held: str) -> list[Edit]:
    edits = [edit for arg in without_contract(args) for edit in wrapped(arg, mode.value, held)]
    if mode is Mode.OWN:
        written = [arg.annotation.value for arg in args if isinstance(arg.annotation, ast.Subscript)]
        edits += [replaced(name, OWN) for name in written if named(name, (INOUT,))]
    return list(dict.fromkeys(edits))


def stores_whole(n: ast.AST, name: str) -> bool:
    if isinstance(n, ast.Assign | ast.AnnAssign):
        targets = n.targets if isinstance(n, ast.Assign) else [n.target]
        return n.value is not None and named(n.value, (name,)) and any(not isinstance(t, ast.Name) for t in targets)
    adds = isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("append", "add")
    return adds and any(named(arg, (name,)) for arg in n.args)


def no_contract(prog: Signatures, func: str, param: Param, mode: Mode) -> Fix | None:
    node, method = prog.funcs[func].node, func.rpartition(".")[2]
    if fixed_method(prog, func):
        return help_only(f"CPython calls `{method}` with objects others hold; work on a copy")
    if param.kind is ParamKind.PACKED:
        return help_only(f"the call makes `*{param.name}` for this function alone; keep `copy.deepcopy({param.name})`")
    if mode is Mode.INOUT and param.default is not None and not gives_stream(param.default):
        return help_only("an `inout[...]` parameter has no default; take the value from every caller")
    if prog.funcs[func].lam:
        return help_only("a `Callable[...]` lends its arguments read-only; call a function that takes `inout[...]`")
    if mode is Mode.OWN and receives(prog, func, param) and any(stores_whole(n, param.name) for n in walk(node)):
        return help_only(HELD_BY_ANOTHER)
    return None


def receives(prog: Signatures, func: str, param: Param) -> bool:
    return prog.funcs[func].receiver and prog.funcs[func].params[0] is param


def contract_fix(prog: Signatures, func: str, param: Param, mode: Mode) -> Fix:
    absent = isinstance(param.type, OptT) and param.default is not None and is_none(param.default)
    mode = Mode.OWN if absent and mode is Mode.INOUT else mode
    refused = no_contract(prog, func, param, mode)
    if refused is not None:
        return refused
    own_object = receives(prog, func, param)
    held = "Self" if own_object else show(param.type)
    args = [arg for arg in written_args(prog, func, param.name) if not inside_library(arg)]
    edits = contract_edits(args, mode, held)
    needs = [("typethon", mode.value)]
    needs += [("typing", "Self")] if own_object and any(arg.annotation is None for arg in args) else []
    turned = any(edit.content == OWN for edit in edits)
    safe = Applicability.UNSAFE if turned else Applicability.SAFE
    return Fix(SAID[mode], safe if edits else Applicability.DISPLAY, tuple(edits), tuple(needs))


def declaring(body: list[ast.stmt], names: list[str]) -> ast.Global | None:
    for stmt in body:
        if isinstance(stmt, ast.Global):
            return stmt
        if any(isinstance(n, ast.Name) and n.id in names for n in walk(stmt)):
            return None
    return None


def declared_change(function: ast.FunctionDef | ast.AsyncFunctionDef, names: list[str], file: int | None) -> Fix:
    body, listed = function.body, ", ".join(names)
    first, written = body[is_docstring(body[0]) and len(body) > 1], declaring(body, names)
    said = f"declare `global {listed}` in it"
    edit = line_before(first, f"global {listed}") if written is None else written_after(written, f", {listed}")
    return Fix(said, Applicability.SAFE, (of_file(edit, file),))


def contract_passed(errors: Diagnostics, e: ast.Name) -> CompileError:
    message = f"`{e.id}` stands only in a signature: write the value itself here"
    nodes = list(walk(ast.parse(errors.text_at(e))))
    around: list[tuple[ast.expr, ast.expr]] = []
    around += [(n, n.slice) for n in nodes if isinstance(n, ast.Subscript) and written_at(n.value, e)]
    around += [(n, n.args[0]) for n in nodes if isinstance(n, ast.Call) and len(n.args) == 1 and written_at(n.func, e)]
    if not around:
        return error_at(e, Code.UNSUPPORTED_SYNTAX, message, help_only("leave it out"))
    ((whole, held), *_) = around
    fix = Fix(f"write `{source_text(held)}`", Applicability.SAFE, (replaced(whole, source_text(held)),))
    return error_at(e, Code.UNSUPPORTED_SYNTAX, message, fix)


def written_at(node: ast.expr, e: ast.Name) -> bool:
    return isinstance(node, ast.Name) and (node.lineno, node.col_offset) == (e.lineno, e.col_offset)
