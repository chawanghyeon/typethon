import ast
import operator
from collections.abc import Callable, Container
from dataclasses import dataclass, field
from typing import TypeGuard

from typethon.astutil import (
    Comprehension,
    access_path,
    call_args,
    every_arg,
    generic_params,
    named,
    named_base,
    string_literal,
    type_arguments,
    type_names,
    unquoted,
)
from typethon.codes import Code
from typethon.errors import (
    FILE_START,
    Applicability,
    CompileError,
    Diagnostics,
    Fix,
    already_named,
    deleted_lines,
    error_at,
    error_in,
    help_only,
    inserted,
    replaced,
)
from typethon.program import Enumeration
from typethon.types import EXCEPTIONS

ALLOWED_IMPORTS = {
    ("__future__", "annotations"),
    ("collections.abc", "Callable"),
    ("collections.abc", "Iterable"),
    ("collections.abc", "Iterator"),
    ("collections.abc", "Mapping"),
    ("collections.abc", "Sequence"),
    ("dataclasses", "dataclass"),
    ("enum", "Enum"),
    ("enum", "auto"),
    ("typethon", "inout"),
    ("typethon", "own"),
    ("typing", "Final"),
    ("typing", "Generic"),
    ("typing", "NamedTuple"),
    ("typing", "Optional"),
    ("typing", "Self"),
    ("typing", "TypeVar"),
    ("typing", "Union"),
}
ABSTRACT = ("Sequence", "Iterable")
IMPORTED_NAMES = {name: module for module, name in ALLOWED_IMPORTS if module != "__future__"}
IMPORTED_MODULES = ("copy", "math")
BUILTINS = {
    "len",
    "bool",
    "chr",
    "ord",
    "divmod",
    "round",
    "hex",
    "bin",
    "oct",
    "print",
    "str",
    "repr",
    "int",
    "float",
    "abs",
    "min",
    "max",
    "range",
    "enumerate",
    "zip",
    "reversed",
    "sorted",
    "sum",
    "any",
    "all",
    "isinstance",
    "next",
}
DEPRECATED_ALIASES = {"Dict": "dict", "List": "list", "Set": "set", "Tuple": "tuple"}
GUARD = '`if __name__ == "__main__"` guard'
FUTURE_IMPORT = "from __future__ import annotations"
FUTURE_HELP = f"add `{FUTURE_IMPORT}`, so CPython does not evaluate annotations"
GUARD_TEXT = '\n\nif __name__ == "__main__":\n    main()\n'


CONSTANT_OPERATORS: dict[type[ast.AST], Callable[..., object]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.BitAnd: operator.and_,
    ast.BitOr: operator.or_,
    ast.BitXor: operator.xor,
    ast.LShift: operator.lshift,
    ast.RShift: operator.rshift,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
    ast.Invert: operator.invert,
    ast.Not: operator.not_,
}
LITERAL_PARTS = (ast.Constant, ast.UnaryOp, ast.BinOp, ast.Tuple, ast.Load)
CONSTANT_PARTS = (*LITERAL_PARTS, ast.Name, *CONSTANT_OPERATORS)


@dataclass
class Constant:
    value: ast.expr
    annotation: ast.expr | None


@dataclass
class Module:
    classes: list[ast.ClassDef]
    funcs: list[ast.FunctionDef]
    math: bool
    copy: bool
    constants: dict[str, Constant]
    guard: bool = False
    exports: list[str] | None = None
    exceptions: list[ast.ClassDef] = field(default_factory=list)
    postponed: bool = False
    import_line: int = 1
    executable: bool = True
    enums: dict[str, Enumeration] = field(default_factory=dict)
    records: dict[str, ast.ClassDef] = field(default_factory=dict)
    type_vars: dict[str, ast.Assign] = field(default_factory=dict)
    generic_classes: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def bases(self) -> dict[str, str]:
        return {node.name: base_name(node) for node in self.exceptions}

    def definitions(self) -> set[str]:
        named = {f.name for f in self.funcs} | {c.name for c in self.classes} | set(self.enums) | set(self.records)
        return named | set(self.type_vars)


class NegativeLiterals(ast.NodeTransformer):
    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.expr:
        self.generic_visit(node)
        value = node.operand.value if isinstance(node.operand, ast.Constant) else None
        if isinstance(node.op, ast.USub) and type(value) in (int, float):
            assert isinstance(value, int | float)
            return ast.copy_location(ast.Constant(-value), node)
        return node


def validate(tree: ast.Module, errors: Diagnostics, executable: bool = True) -> Module:
    NegativeLiterals().visit(tree)
    with errors.within():
        validate_text(tree)
    module = Module([], [], False, False, {}, import_line=import_line(tree), executable=executable)
    names: set[str] = set()
    for node in tree.body:
        with errors.within():
            names |= top_level_item(node, module, tree)
    errors.abort_if_errors()
    with errors.within():
        module.guard = validate_guards(tree, executable)
    with errors.within():
        validate_exception_names(module)
    with errors.within():
        validate_exports(tree, module)
    with errors.within():
        validate_imported_names(tree, names, module.import_line)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            with errors.within():
                validate_generator(node, names, module.import_line)
    for func in [*module.funcs, *methods_of(module.classes)]:
        for node in nested_functions(func):
            with errors.within():
                validate_plain_function(node)
    module.postponed = "annotations" in names
    if not module.postponed:
        with errors.within():
            validate_annotation_order(tree)
    errors.abort_if_errors()
    return module


def first_statement(tree: ast.Module, skipped: Callable[[ast.stmt], bool]) -> int:
    rest = [node for node in tree.body if not skipped(node)]
    return (
        min([rest[0].lineno, *(d.lineno for d in getattr(rest[0], "decorator_list", []))]) if rest else end_line(tree)
    )


def is_docstring(node: ast.stmt) -> bool:
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)


def is_future_import(node: ast.stmt) -> bool:
    return isinstance(node, ast.ImportFrom) and node.module == "__future__"


def import_line(tree: ast.Module) -> int:
    return first_statement(tree, lambda node: is_docstring(node) or is_future_import(node))


def end_line(tree: ast.Module) -> int:
    return (tree.body[-1].end_lineno or 0) + 1 if tree.body else 1


def top_level_item(node: ast.stmt, module: Module, tree: ast.Module) -> set[str]:
    if isinstance(node, ast.ImportFrom) and is_allowed_import(node):
        return {a.name for a in node.names}
    if isinstance(node, ast.Import | ast.ImportFrom) and imported(node) not in IMPORTED_MODULES:
        raise unavailable_import(node, tree)
    if not is_main_guard(node):
        top_level(node, module)
    return set()


def top_level(node: ast.stmt, module: Module) -> None:
    named = constant(node)
    if isinstance(node, ast.Assign) and named is not None and calls_type_var(named[1].value):
        validate_type_var(node, named[0], module)
    elif declares_exports(node) and named is not None:
        module.exports = export_names(node, named[1].value, module.exports)
    elif named is not None:
        validate_constant(node, named[0], named[1], module.constants)
    elif isinstance(node, ast.ClassDef):
        top_class(node, module)
    elif isinstance(node, ast.FunctionDef):
        validate_plain_function(node)
        module.funcs.append(node)
    elif imported(node) in IMPORTED_MODULES:
        setattr(module, str(imported(node)), True)
    else:
        raise error_at(
            node, Code.INVALID_TOP_LEVEL, f"only def, class, imports and the {GUARD} may appear at the top level"
        )


def calls_type_var(value: ast.expr) -> bool:
    return isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "TypeVar"


def validate_type_var(node: ast.Assign, name: str, module: Module) -> None:
    value = node.value
    assert isinstance(value, ast.Call)
    if name in module.definitions() or name in module.constants:
        raise already_named(node, name, "type variable")
    if len(value.args) > 1 or any(k.arg != "bound" for k in value.keywords):
        raise error_at(
            value,
            Code.INVALID_GENERIC,
            "a type variable takes its name and a `bound`; constraints and variance are not supported yet",
            help_only(f'write `{name} = TypeVar("{name}")`'),
        )
    if value.keywords and type_var_bound(node) is None:
        raise error_at(value.keywords[0].value, Code.INVALID_GENERIC, "a `bound` names a class, as `bound=Shape`")
    if not value.args or string_literal(value.args[0]) != name:
        raise error_at(
            value,
            Code.INVALID_GENERIC,
            "`TypeVar` takes the name of the variable it is assigned to, as mypy asks",
            Fix(f'name it "{name}"', Applicability.SAFE, (replaced(value, f'TypeVar("{name}")'),)),
        )
    module.type_vars[name] = node


def type_var_bound(node: ast.Assign) -> str | None:
    value = node.value
    assert isinstance(value, ast.Call)
    if not value.keywords:
        return None
    bound = unquoted(value.keywords[0].value)
    return bound.id if isinstance(bound, ast.Name) else None


def is_generic(node: ast.FunctionDef, type_vars: Container[str]) -> bool:
    names = set().union(*(type_names(arg.annotation) for arg in every_arg(node)))
    return any(name in type_vars or name in ABSTRACT for name in names)


def top_class(node: ast.ClassDef, module: Module) -> None:
    if is_enum(node) or is_record(node):
        if node.name in module.definitions():
            raise already_named(node, node.name, "enum" if is_enum(node) else "NamedTuple")
        if is_enum(node):
            module.enums[node.name] = validate_enum(node)
        else:
            module.records[node.name] = validate_record(node)
    elif any(generic_params(b) is not None for b in node.bases):
        validate_generic_class(node, module)
        validate_class(node)
        module.classes.append(node)
    elif node.bases and not subclass(node, module):
        validate_exception(node, module.bases())
        module.exceptions.append(node)
    else:
        if node.bases:
            validate_base(node, module)
        validate_class(node)
        module.classes.append(node)


def validate_base(node: ast.ClassDef, module: Module) -> None:
    base = node.bases[0]
    name = base_name(node)
    if name not in module.generic_classes:
        return
    if not isinstance(base, ast.Subscript):
        raise error_at(
            base,
            Code.INVALID_CLASS_DEFINITION,
            f"`{name}` is generic, so a class extends one of its copies, as `{name}[int]` or `{name}[T]`",
        )
    parts = type_arguments(base, module.generic_classes[name])
    found = [n.id for part in parts for n in ast.walk(unquoted(part)) if isinstance(n, ast.Name)]
    params = tuple(dict.fromkeys(n for n in found if n in module.type_vars))
    if params:
        module.generic_classes[node.name] = params


def validate_generic_class(node: ast.ClassDef, module: Module) -> None:
    extended = [b for b in node.bases if named_base(b) in module.generic_classes]
    if extended:
        raise error_at(
            extended[0],
            Code.INVALID_CLASS_DEFINITION,
            f"a class that extends `{ast.unparse(extended[0])}` is generic in the type variables it names, "
            "so it lists no `Generic[...]`",
        )
    if len(node.bases) != 1:
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "a generic class has the one base `Generic[...]`; it cannot extend another class yet",
        )
    names: list[str] = []
    for param in generic_params(node.bases[0]) or []:
        if not isinstance(param, ast.Name) or param.id not in module.type_vars or param.id in names:
            raise error_at(
                param,
                Code.INVALID_GENERIC,
                "`Generic[...]` lists type variables made with `TypeVar`, each once",
            )
        names.append(param.id)
    module.generic_classes[node.name] = tuple(names)


def declares_exports(node: ast.stmt) -> bool:
    named = constant(node)
    return named is not None and named[0] == "__all__"


def export_names(node: ast.stmt, value: ast.expr, earlier: list[str] | None) -> list[str]:
    if earlier is not None:
        raise error_at(
            node, Code.INVALID_TOP_LEVEL, "`__all__` is already set", help_only("list every exported name once")
        )
    items = value.elts if isinstance(value, ast.List | ast.Tuple) else [value]
    names = [name for e in items if (name := string_literal(e)) is not None]
    if len(names) != len(items):
        raise error_at(
            node,
            Code.INVALID_TOP_LEVEL,
            "`__all__` is a list of function, class and exception names as string literals",
        )
    return names


def validate_exports(tree: ast.Module, module: Module) -> None:
    declared = next((n for n in tree.body if declares_exports(n)), None)
    defined = module.definitions() | set(module.bases())
    for name in module.exports or []:
        if name not in defined:
            raise error_at(
                declared or tree,
                Code.INVALID_TOP_LEVEL,
                f"`{name}` in `__all__` is not a top-level function, class or exception",
            )


def validate_guards(tree: ast.Module, required: bool) -> bool:
    guards = [node for node in tree.body if is_main_guard(node)]
    if not guards and not required:
        return False
    if not guards:
        fix = Fix(f"add the {GUARD} as the last statement", Applicability.SAFE, (inserted(end_line(tree), GUARD_TEXT),))
        raise error_in(
            FILE_START, Code.INVALID_ENTRY_POINT, f"the program has no {GUARD}, so CPython never runs `main`", fix=fix
        )
    if len(guards) > 1:
        fix = Fix(f"remove the second {GUARD}", Applicability.UNSAFE, (deleted_lines(guards[1]),))
        raise error_at(
            guards[1], Code.INVALID_ENTRY_POINT, f"the {GUARD} appears twice; CPython would run `main` twice", fix
        )
    if tree.body[-1] is not guards[0]:
        moved = (deleted_lines(guards[0]), inserted(end_line(tree), GUARD_TEXT))
        raise error_at(
            guards[0],
            Code.INVALID_ENTRY_POINT,
            f"the {GUARD} must be the last statement; CPython runs it before the definitions below it exist",
            Fix(f"move the {GUARD} to the end", Applicability.UNSAFE, moved),
        )
    validate_guard(guards[0])
    return True


def annotations(tree: ast.AST) -> list[ast.expr]:
    found: list[ast.expr] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.arg | ast.AnnAssign) and node.annotation is not None:
            found.append(node.annotation)
        if isinstance(node, ast.FunctionDef) and node.returns is not None:
            found.append(node.returns)
        if isinstance(node, ast.FunctionDef | ast.ClassDef):
            found += node.decorator_list
        if isinstance(node, ast.ClassDef):
            found += node.bases
    return found


def validate_imported_names(tree: ast.Module, names: set[str], line: int) -> None:
    for part in (n for e in annotations(tree) for n in ast.walk(e)):
        if isinstance(part, ast.Name) and part.id in IMPORTED_NAMES and part.id not in names:
            statement = f"from {IMPORTED_NAMES[part.id]} import {part.id}"
            fix = Fix(f"add `{statement}`", Applicability.SAFE, (inserted(line, statement + "\n"),))
            raise error_at(part, Code.MISSING_IMPORT, f"`{part.id}` is used without an import", fix)


def is_callable(annotation: ast.expr | None) -> TypeGuard[ast.Subscript]:
    return isinstance(annotation, ast.Subscript) and named(annotation.value, ("Callable",))


def iterated_type(returns: ast.expr | None) -> ast.expr | None:
    if isinstance(returns, ast.Subscript) and named(returns.value, ("Iterator",)):
        return returns.slice
    return None


def own_nodes(node: ast.FunctionDef) -> list[ast.AST]:
    out: list[ast.AST] = []
    work: list[ast.AST] = list(node.body)
    while work:
        current = work.pop()
        out.append(current)
        if not isinstance(current, ast.FunctionDef | ast.Lambda):
            work += ast.iter_child_nodes(current)
    return out


def yields(node: ast.FunctionDef) -> bool:
    return any(isinstance(n, ast.Yield | ast.YieldFrom) for n in own_nodes(node))


def methods_of(classes: list[ast.ClassDef]) -> list[ast.FunctionDef]:
    return [item for c in classes for item in c.body if isinstance(item, ast.FunctionDef)]


def validate_generator(node: ast.FunctionDef, names: set[str], line: int) -> None:
    returns = node.returns
    if returns is None:
        return
    item = iterated_type(unquoted(returns))
    if item is not None and not yields(node):
        raise error_at(
            returns,
            Code.INVALID_GENERATOR,
            f"`{node.name}` returns an iterator but has no `yield`",
            help_only("an iterator comes only from calling a function that yields"),
        )
    if item is not None or not yields(node):
        return
    edits = [replaced(returns, f"Iterator[{ast.unparse(returns)}]")]
    if "Iterator" not in names:
        edits.append(inserted(line, "from collections.abc import Iterator\n"))
    fix = Fix("annotate it `Iterator[...]` of the type it yields", Applicability.UNSAFE, tuple(edits))
    raise error_at(returns, Code.INVALID_GENERATOR, f"`{node.name}` has `yield`, so calling it gives an iterator", fix)


def eager_annotations(node: ast.stmt) -> list[ast.expr]:
    if isinstance(node, ast.ClassDef):
        return [e for item in node.body for e in eager_annotations(item)]
    if isinstance(node, ast.FunctionDef):
        return [e for e in annotations(node.args) if e is not None] + ([node.returns] if node.returns else [])
    return [node.annotation] if isinstance(node, ast.AnnAssign) else []


def validate_annotation_order(tree: ast.Module) -> None:
    later = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
    for node in tree.body:
        for part in (n for e in eager_annotations(node) for n in ast.walk(e)):
            if named(part, later):
                line = first_statement(tree, is_docstring)
                fix = Fix(FUTURE_HELP, Applicability.SAFE, (inserted(line, FUTURE_IMPORT + "\n"),))
                raise error_at(
                    part,
                    Code.FORWARD_REFERENCE,
                    f"`{part.id}` is not defined yet where CPython evaluates this annotation",
                    fix,
                )
        if isinstance(node, ast.ClassDef):
            later.discard(node.name)


def validate_text(tree: ast.Module) -> None:
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and not utf8(node.value):
            raise error_at(node, Code.INVALID_SYNTAX, "a string cannot hold a lone surrogate; strings are UTF-8")


def utf8(text: str) -> bool:
    try:
        text.encode()
    except UnicodeEncodeError:
        return False
    return True


def constant(node: ast.stmt) -> tuple[str, Constant] | None:
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id, Constant(node.value, None)
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
        return node.target.id, Constant(node.value, final_type(node.annotation))
    return None


def final_type(annotation: ast.expr) -> ast.expr | None:
    if isinstance(annotation, ast.Name) and annotation.id == "Final":
        return None
    if isinstance(annotation, ast.Subscript) and final_type(annotation.value) is None:
        return annotation.slice
    return annotation


def validate_constant(node: ast.stmt, name: str, value: Constant, constants: dict[str, Constant]) -> None:
    if name in constants:
        raise error_at(
            node, Code.NAME_CONFLICT, f"`{name}` is already a module constant", help_only("bind each constant once")
        )
    none = next((part for part in ast.walk(value.value) if is_none(part)), None)
    if none is not None:
        raise error_at(none, Code.INVALID_CONSTANT, "a module constant cannot be None")
    validate_constant_shape(value.value, constants, "a module constant")
    constants[name] = value


def validate_constant_shape(value: ast.expr, known: Container[str], what: str) -> None:
    for part in ast.walk(value):
        unknown = isinstance(part, ast.Name) and part.id not in known
        operator = getattr(part, "op", None)
        if not isinstance(part, CONSTANT_PARTS) or unknown or (operator and type(operator) not in CONSTANT_OPERATORS):
            raise error_at(
                part,
                Code.INVALID_CONSTANT,
                f"{what} is built from literals, operators, tuples and earlier module constants",
            )


def is_record(node: ast.ClassDef) -> bool:
    return based_on(node, "NamedTuple")


def validate_record(node: ast.ClassDef) -> ast.ClassDef:
    single_base(node, "a NamedTuple", "NamedTuple")
    defaulted = None
    for item in node.body:
        if not is_field(item):
            raise error_at(
                item,
                Code.UNSUPPORTED_SYNTAX,
                "a NamedTuple holds only fields like `x: int`; methods are not supported yet",
                help_only("use a `@dataclass` class for a value with methods"),
            )
        if item.value is not None:
            defaulted = item
        elif defaulted is not None:
            raise error_at(
                item,
                Code.INVALID_CLASS_DEFINITION,
                f"field `{ast.unparse(item.target)}` without a default follows `{ast.unparse(defaulted.target)}`, "
                "which has one, as CPython rejects",
            )
    return node


def based_on(node: ast.ClassDef, base: str) -> bool:
    return any(named(b, (base,)) for b in node.bases)


def single_base(node: ast.ClassDef, what: str, base: str) -> None:
    if node.keywords or node.decorator_list or len(node.bases) != 1:
        message = f"{what} has the one base `{base}` and no decorator or keyword"
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, message)


def is_enum(node: ast.ClassDef) -> bool:
    return based_on(node, "Enum")


def validate_enum(node: ast.ClassDef) -> Enumeration:
    single_base(node, "an enum", "Enum")
    named = [enum_member(item, node.name) for item in node.body]
    names = [name for name, _ in named]
    for i, name in enumerate(names):
        if name in names[:i]:
            raise error_at(node.body[i], Code.NAME_CONFLICT, f"`{node.name}` already has a member `{name}`")
    values = [value for _, value in named]
    if None in values and any(v is not None for v in values):
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "an enum numbers its members with `auto()` only when every member uses it",
            help_only("write `auto()` for every member, or a value for every member"),
        )
    numbered = [i + 1 if v is None else v for i, v in enumerate(values)]
    if len({type(v) for v in numbered}) > 1:
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, "the members of an enum are all `int` or all `str`")
    for i, v in enumerate(numbered):
        if v in numbered[:i]:
            first = names[numbered.index(v)]
            raise error_at(
                node.body[i],
                Code.INVALID_CLASS_DEFINITION,
                f"`{names[i]}` has the value of `{first}`, which CPython makes another name for `{first}`",
                help_only("give each member its own value"),
            )
    return Enumeration(node.name, tuple(names), tuple(numbered), node)


def enum_member(item: ast.stmt, owner: str) -> tuple[str, int | str | None]:
    shape = 'an enum body holds only members such as `RED = 1`, `RED = "red"` or `RED = auto()`'
    if isinstance(item, ast.FunctionDef):
        raise error_at(
            item,
            Code.INVALID_CLASS_DEFINITION,
            "an enum holds no methods yet",
            help_only(f"write a top-level function that takes the member, such as `def {item.name}(m: {owner})`"),
        )
    named = constant(item) if isinstance(item, ast.Assign) else None
    if named is None:
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, shape)
    name, value = named[0], named[1].value
    if name.startswith("_") or name in ("name", "value"):
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, f"`{name}` is not a member name an enum can use")
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "auto":
        if value.args or value.keywords:
            raise error_at(value, Code.INVALID_CLASS_DEFINITION, "`auto()` takes no arguments")
        return name, None
    found = value.value if isinstance(value, ast.Constant) else None
    if not isinstance(found, int | str) or isinstance(found, bool):
        raise error_at(value, Code.INVALID_CLASS_DEFINITION, shape)
    return name, found


def subclass(node: ast.ClassDef, module: Module) -> bool:
    return named_base(node.bases[0]) in {c.name for c in module.classes}


def base_name(node: ast.ClassDef) -> str:
    name = named_base(node.bases[0])
    assert name is not None
    return name


def caught(handler: ast.ExceptHandler) -> list[str]:
    if handler.type is None:
        raise error_at(
            handler,
            Code.INVALID_EXCEPT,
            "a bare `except:` names no exception",
            Fix(
                "catch `Exception`, as CPython's bare `except:` also catches `KeyboardInterrupt`",
                Applicability.UNSAFE,
                (inserted(handler.lineno, " Exception", handler.col_offset + len("except")),),
            ),
        )
    names = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    for n in names:
        if not isinstance(n, ast.Name):
            raise error_at(
                n,
                Code.INVALID_EXCEPT,
                "`except` takes an exception class or a tuple of them, as in `except (KeyError, IndexError):`",
            )
    return [n.id for n in names if isinstance(n, ast.Name)]


def validate_exception(node: ast.ClassDef, known: dict[str, str]) -> None:
    if len(node.bases) != 1 or node.keywords or not isinstance(node.bases[0], ast.Name):
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "an exception class has one base exception, as in `class ParseError(ValueError): pass`",
        )
    base = base_name(node)
    if base not in EXCEPTIONS and base not in known:
        raise error_at(
            node.bases[0],
            Code.INVALID_CLASS_DEFINITION,
            f"`{base}` is neither an exception typethon raises nor a class defined above `{node.name}`",
        )
    if node.decorator_list:
        raise error_at(
            node.decorator_list[0],
            Code.INVALID_CLASS_DEFINITION,
            "an exception class takes no decorator; `@dataclass` is for values",
        )
    if node.name in EXCEPTIONS:
        raise error_at(
            node,
            Code.NAME_CONFLICT,
            f"`{node.name}` is a builtin exception",
            help_only("choose another exception name"),
        )
    extra = [item for item in node.body if not isinstance(item, ast.Pass)]
    if extra:
        raise error_at(
            extra[0],
            Code.INVALID_CLASS_DEFINITION,
            "an exception class holds only `pass`; its message is the argument of `raise`",
        )


def validate_exception_names(module: Module) -> None:
    taken = module.definitions() | set(module.constants)
    for node in module.exceptions:
        if node.name in taken:
            raise already_named(node, node.name, "exception")


def raised(s: ast.Raise) -> tuple[str, ast.expr | None]:
    assert s.exc is not None
    if s.cause is not None:
        raise error_at(
            s,
            Code.UNSUPPORTED_SYNTAX,
            "`raise ... from` is not supported",
            Fix(
                "raise the new exception on its own",
                Applicability.UNSAFE,
                (replaced(s, f"raise {ast.unparse(s.exc)}" if s.exc else "raise"),),
            ),
        )
    call = s.exc if isinstance(s.exc, ast.Call) else None
    name = call.func if call is not None else s.exc
    if not isinstance(name, ast.Name) or (call is not None and call.keywords):
        raise error_at(
            s.exc,
            Code.INVALID_RAISE,
            "`raise` takes an exception class or one call of it, as in `raise ValueError(message)`",
        )
    args = call.args if call is not None else []
    if len(args) > 1:
        raise error_at(args[1], Code.INVALID_RAISE, "an exception takes at most one argument, its message")
    return name.id, args[0] if args else None


def without_alias(node: ast.ImportFrom, alias: ast.alias, tree: ast.Module, builtin: str) -> Fix:
    kept = [a.name for a in node.names if a is not alias]
    statement = replaced(node, f"from typing import {', '.join(kept)}") if kept else deleted_lines(node)
    uses = [replaced(n, builtin) for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == alias.name]
    return Fix(f"write `{builtin}[...]`", Applicability.SAFE, (statement, *uses))


def unavailable_import(node: ast.Import | ast.ImportFrom, tree: ast.Module) -> CompileError:
    module_name = node.module if isinstance(node, ast.ImportFrom) else None
    names = [(module_name, a) for a in node.names]
    module, alias = next((m, a) for m, a in names if (m, a.name) not in ALLOWED_IMPORTS or a.asname is not None)
    if alias.asname is not None:
        return error_at(node, Code.INVALID_IMPORT, f"`{alias.name}` is imported under its own name, without `as`")
    if isinstance(node, ast.ImportFrom) and module == "typing" and alias.name in DEPRECATED_ALIASES:
        fix = without_alias(node, alias, tree, DEPRECATED_ALIASES[alias.name])
        return error_at(
            node, Code.DEPRECATED_ALIAS, f"`typing.{alias.name}` is deprecated since Python 3.9 (PEP 585)", fix
        )
    found = f"{module}.{alias.name}" if module else alias.name
    provided = [f"`import {m}`" for m in IMPORTED_MODULES]
    provided += [f"`from {m} import {n}`" for m, n in sorted(ALLOWED_IMPORTS)]
    return error_at(node, Code.UNRESOLVED_IMPORT, f"typethon has no `{found}`; it provides {', '.join(provided)}")


def imported(node: ast.stmt) -> str | None:
    if isinstance(node, ast.Import) and len(node.names) == 1 and node.names[0].asname is None:
        return node.names[0].name
    return None


def is_constant(e: ast.AST, value: bool | None) -> bool:
    return isinstance(e, ast.Constant) and e.value is value


def is_none(e: ast.AST) -> bool:
    return is_constant(e, None)


def is_store(n: ast.AST) -> TypeGuard[ast.Name]:
    return isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)


def calls_builtin(e: ast.expr, name: str) -> TypeGuard[ast.Call]:
    return isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id == name


def collected(e: Comprehension) -> ast.expr:
    if isinstance(e, ast.DictComp):
        return ast.copy_location(ast.Tuple([e.key, e.value], ast.Load()), e.key)
    return e.elt


def empty_set(e: ast.expr) -> bool:
    return isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id == "set" and not call_args(e)


def folded(e: ast.expr) -> bool:
    return all(isinstance(n, (*LITERAL_PARTS, ast.unaryop, ast.operator)) for n in ast.walk(e))


def frozen_displays(root: ast.AST) -> set[ast.Set]:
    return {n for n in ast.walk(root) if isinstance(n, ast.Set) and len(n.elts) >= 3 and all(map(folded, n.elts))}


def loaded(name: str, node: ast.AST) -> ast.Name:
    return ast.copy_location(ast.Name(name, ast.Load()), node)


def store_name(name: str, node: ast.AST) -> ast.Name:
    return ast.copy_location(ast.Name(name, ast.Store()), node)


def is_allowed_import(node: ast.stmt) -> bool:
    return isinstance(node, ast.ImportFrom) and all(
        (node.module, a.name) in ALLOWED_IMPORTS and a.asname is None for a in node.names
    )


def is_main_guard(node: ast.stmt) -> TypeGuard[ast.If]:
    if not isinstance(node, ast.If) or node.orelse:
        return False
    test = node.test
    return (
        isinstance(test, ast.Compare)
        and isinstance(test.left, ast.Name)
        and test.left.id == "__name__"
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Eq)
        and isinstance(test.comparators[0], ast.Constant)
        and test.comparators[0].value == "__main__"
    )


def calls_main(s: ast.stmt) -> bool:
    return isinstance(s, ast.Expr) and calls_builtin(s.value, "main") and not call_args(s.value)


def validate_guard(node: ast.If) -> None:
    extra = [s for i, s in enumerate(node.body) if i or not calls_main(s)]
    if extra:
        raise error_at(extra[0], Code.INVALID_ENTRY_POINT, f"the {GUARD} may only call `main()`")


def validate_class(node: ast.ClassDef) -> None:
    bases = [b for b in node.bases if generic_params(b) is None]
    if len(bases) > 1 or node.keywords or not all(isinstance(b, ast.Name | ast.Subscript) for b in bases):
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, "a class has one base class, as in `class Square(Shape):`")
    for deco in node.decorator_list:
        if not (isinstance(deco, ast.Name) and deco.id == "dataclass"):
            raise error_at(deco, Code.INVALID_CLASS_DEFINITION, "the only class decorator allowed is `@dataclass`")
    init = initializer(node)
    if not node.decorator_list and init is None and not bases:
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "a class needs `@dataclass` or an `__init__` method, either of which builds its objects",
        )
    validate_class_body(node, init)


def validate_class_body(node: ast.ClassDef, init: ast.FunctionDef | None) -> None:
    for item in node.body:
        if isinstance(item, ast.Pass):
            continue
        if isinstance(item, ast.FunctionDef):
            validate_method(item)
            continue
        if not is_field(item):
            raise error_at(
                item,
                Code.INVALID_CLASS_DEFINITION,
                "a class body holds only field annotations like `x: int` and methods",
            )
        if (init is not None or not node.decorator_list) and item.value is not None:
            raise error_at(
                item,
                Code.INVALID_CLASS_DEFINITION,
                "a class attribute is shared by every object",
                help_only(f"assign `self.{ast.unparse(item.target)}` in `__init__`"),
            )


INIT_RETURNS = "`__init__` returns None, as CPython requires"


def initializer(node: ast.ClassDef) -> ast.FunctionDef | None:
    return next((i for i in node.body if isinstance(i, ast.FunctionDef) and i.name == "__init__"), None)


def validate_initializer(node: ast.FunctionDef) -> None:
    if node.decorator_list:
        raise error_at(node.decorator_list[0], Code.INVALID_CLASS_DEFINITION, "`__init__` takes no decorator")
    if node.returns is not None and not is_none(node.returns):
        raise error_at(node.returns, Code.INVALID_RETURN_TYPE, INIT_RETURNS)


def is_field(item: ast.stmt) -> TypeGuard[ast.AnnAssign]:
    return isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)


METHOD_DECORATORS = ("staticmethod", "classmethod", "property")
FIRST_PARAMETERS = {None: "self", "classmethod": "cls", "property": "self"}


def method_decorator(node: ast.FunctionDef) -> str | None:
    if not node.decorator_list:
        return None
    deco = node.decorator_list[0]
    if len(node.decorator_list) > 1 or not named(deco, METHOD_DECORATORS):
        raise error_at(
            deco,
            Code.INVALID_CLASS_DEFINITION,
            "a method takes one decorator, `@staticmethod`, `@classmethod` or `@property`",
        )
    return deco.id


def validate_method(node: ast.FunctionDef) -> None:
    if node.name == "__init__":
        validate_initializer(node)
    elif node.name.startswith("__") and node.name.endswith("__"):
        raise error_at(node, Code.UNSUPPORTED_SYNTAX, f"special method `{node.name}` is not supported")
    kind = method_decorator(node)
    args = node.args.args
    first = FIRST_PARAMETERS.get(kind)
    if first is not None and (not args or args[0].arg != first):
        raise error_at(
            node, Code.INVALID_CLASS_DEFINITION, f"method `{node.name}` needs `{first}` as its first parameter"
        )
    if kind == "property" and len(args) > 1:
        raise error_at(args[1], Code.INVALID_CLASS_DEFINITION, f"property `{node.name}` takes only `self`")
    validate_function(node, receiver=first is not None)


def nested_functions(func: ast.FunctionDef) -> list[ast.FunctionDef]:
    return [n for n in ast.walk(func) if isinstance(n, ast.FunctionDef) and n is not func]


def validate_plain_function(node: ast.FunctionDef) -> None:
    if node.decorator_list:
        raise error_at(node, Code.UNSUPPORTED_SYNTAX, "function decorators are not supported")
    validate_function(node)


def validate_function(node: ast.FunctionDef, receiver: bool = False) -> None:
    args = node.args
    if args.posonlyargs:
        raise error_at(node, Code.UNSUPPORTED_SYNTAX, "positional-only parameters are not supported")
    if args.kwarg:
        raise error_at(args.kwarg, Code.UNSUPPORTED_SYNTAX, "`**kwargs` is not supported")
    if node.returns is None:
        raise error_at(
            node, Code.MISSING_ANNOTATION, f"function `{node.name}` needs a return annotation like `-> None`"
        )
    seen: set[str] = set()
    for i, arg in enumerate([*args.args, *([args.vararg] if args.vararg else []), *args.kwonlyargs]):
        if arg.arg in seen:
            raise error_at(arg, Code.INVALID_SYNTAX, f"duplicate argument '{arg.arg}' in function definition")
        seen.add(arg.arg)
        if arg.annotation is None and not (receiver and i == 0):
            raise error_at(arg, Code.MISSING_ANNOTATION, f"parameter `{arg.arg}` needs a type annotation")


def stored_roots(targets: list[ast.expr]) -> set[str]:
    return {root.id for t in targets if isinstance(root := access_path(t)[0], ast.Name)}


def index_names(targets: list[ast.expr]) -> set[str]:
    subscripts = [n for t in targets for n in ast.walk(t) if isinstance(n, ast.Subscript)]
    return {n.id for sub in subscripts for n in ast.walk(sub.slice) if isinstance(n, ast.Name)}
