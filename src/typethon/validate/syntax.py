import ast
import operator
import sys
from collections.abc import Callable, Container
from dataclasses import dataclass, field
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Diagnostics,
    Fix,
    already_named,
    error_at,
    help_only,
    inserted,
    inside_library,
    replaced,
)
from typethon.middle.conversions import MATH_CONSTANTS
from typethon.middle.datetimes import EXPORTS, normalize
from typethon.middle.decimals import DECIMAL_NAMES
from typethon.middle.modes import Modes
from typethon.middle.program import Enumeration
from typethon.middle.system import SYSTEM_MODULES, dotted, logger_name
from typethon.middle.typed_keys import TypedDecl
from typethon.middle.types import HIDDEN_TYPES, PRIMS
from typethon.syntax.astutil import (
    Comprehension,
    access_path,
    calls_builtin,
    display_items,
    every_arg,
    field_name,
    free_name,
    generic_params,
    global_names,
    has_yield,
    is_coroutine,
    is_docstring,
    is_none,
    is_store,
    listed_items,
    named,
    named_base,
    own_nodes,
    placed,
    plain_names,
    source_text,
    stores_part,
    string_literal,
    subscripts,
    takes_type_variables,
    type_arguments,
    type_names,
    unquoted,
)
from typethon.validate.class_shape import (
    Constant,
    attributes_of,
    base_name,
    constant,
    declared_alias,
    is_async_context_manager,
    is_context_manager,
    is_enum,
    is_field,
    is_record,
    is_type_form,
    methods_of,
    new_type_call,
    type_annotations,
    validate_class,
    validate_enum,
    validate_exception,
    validate_function,
    validate_mixins,
    validate_record,
)
from typethon.validate.dataclass_shape import is_field_call
from typethon.validate.entry_guard import GUARD, is_main_guard, run_target, validate_guards
from typethon.validate.exception_classes import Thrown, lower_exception_classes
from typethon.validate.imports import (
    ALLOWED_IMPORTS,
    IMPORTED_MODULES,
    IMPORTED_NAMES,
    REFUSED_BUILTINS,
    end_line,
    imported,
    is_allowed_import,
    unavailable_import,
)
from typethon.validate.markers import Markers, erase_markers, protocol_misuse, protocol_parameters
from typethon.validate.module_values import builds_at_start, declare_value, module_value_function, validate_order
from typethon.validate.shared_attributes import Shared, settle_classes

if sys.version_info >= (3, 12):
    ALLOWED_IMPORTS.add(("typing", "override"))
ABSTRACT = ("Sequence", "Iterable")
BUILTINS = {
    "len",
    "bool",
    "chr",
    "ord",
    "divmod",
    "pow",
    "round",
    "hex",
    "bin",
    "oct",
    "print",
    "str",
    "bytes",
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
    "callable",
    "next",
    "anext",
    "open",
    "input",
    "hash",
    "format",
    "ascii",
}
BYTEARRAY = "`bytearray` is not supported: a buffer that changes in place would share its storage with every view of it"
FUTURE_IMPORT = "from __future__ import annotations"
FUTURE_HELP = f"add `{FUTURE_IMPORT}`, so CPython does not evaluate annotations"
TOP_LEVEL_SHAPE = (
    "the top level holds def, class, imports, `NAME = value`, statements that run when the module loads"
    f" and the {GUARD}; a tuple or chained assignment names no module value"
)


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
class Module:
    classes: list[ast.ClassDef]
    funcs: list[ast.FunctionDef]
    math: bool
    copy: bool
    constants: dict[str, Constant]
    values: dict[str, ast.stmt] = field(default_factory=dict)
    setup: list[tuple[int, ast.stmt]] = field(default_factory=list)
    rebound: set[str] = field(default_factory=set)
    guard: bool = False
    sys: bool = False
    datetime: bool = False
    temporal: frozenset[str] = frozenset()
    exports: list[str] | None = None
    exceptions: list[ast.ClassDef] = field(default_factory=list)
    thrown: Thrown = field(default_factory=Thrown)
    postponed: bool = False
    import_line: int = 1
    executable: bool = True
    enums: dict[str, Enumeration] = field(default_factory=dict)
    records: dict[str, ast.ClassDef] = field(default_factory=dict)
    type_vars: dict[str, ast.Assign] = field(default_factory=dict)
    generic_classes: dict[str, tuple[str, ...]] = field(default_factory=dict)
    attributes: set[str] = field(default_factory=set)
    aliases: dict[str, ast.expr] = field(default_factory=dict)
    new_types: dict[str, ast.Call] = field(default_factory=dict)
    markers: Markers = field(default_factory=Markers)
    asyncio: bool = False
    async_entry: bool = False
    systems: set[str] = field(default_factory=set)
    loggers: dict[str, str] = field(default_factory=dict)
    modes: Modes = field(default_factory=Modes)
    gone: set[str] = field(default_factory=set)
    shared: Shared = field(default_factory=dict)
    model_names: set[str] = field(default_factory=set)
    typed_dicts: dict[str, TypedDecl] = field(default_factory=dict)

    def bases(self) -> dict[str, str]:
        return {node.name: base_name(node) for node in self.exceptions} | self.thrown.bases

    def definitions(self) -> set[str]:
        named = {f.name for f in self.funcs} | {c.name for c in self.classes} | set(self.enums) | set(self.records)
        return named | set(self.type_vars)

    def type_names(self) -> set[str]:
        return set(self.aliases) | set(self.new_types)

    def known_types(self) -> set[str]:
        return {*PRIMS, *HIDDEN_TYPES, *self.definitions(), *self.type_names()}


class NegativeLiterals(ast.NodeTransformer):
    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.expr:
        self.generic_visit(node)
        value = node.operand.value if isinstance(node.operand, ast.Constant) else None
        if isinstance(node.op, ast.USub) and type(value) in (int, float):
            assert isinstance(value, int | float)
            return placed(ast.Constant(-value), node)
        return node


def shadows_math(func: ast.FunctionDef) -> bool:
    return any((isinstance(n, ast.arg) and n.arg == "math") or (is_store(n) and n.id == "math") for n in ast.walk(func))


class MathConstants(ast.NodeTransformer):
    def __init__(self) -> None:
        self.used: list[ast.Attribute] = []

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        if not shadows_math(node):
            self.generic_visit(node)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if named(node.value, ("math",)) and node.attr in MATH_CONSTANTS and isinstance(node.ctx, ast.Load):
            self.used.append(node)
            return placed(ast.Constant(MATH_CONSTANTS[node.attr]), node)
        self.generic_visit(node)
        return node


def undefined(node: ast.AST, name: str, code: Code, message: str) -> CompileError:
    if name == "bytearray":
        advice = "change a `list[int]` and call `bytes(items)`, or build a new `bytes`"
        return error_at(node, Code.UNSUPPORTED_SYNTAX, BYTEARRAY, help_only(advice))
    if name in REFUSED_BUILTINS:
        reason, advice = REFUSED_BUILTINS[name]
        return error_at(node, Code.UNSUPPORTED_SYNTAX, reason, help_only(advice))
    return error_at(node, code, message)


GENERATOR_FORMS = {"Generator": ("Iterator", 3), "AsyncGenerator": ("AsyncIterator", 2)}


class GeneratorTypes(ast.NodeTransformer):
    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        self.generic_visit(node)
        form = next((n for n in GENERATOR_FORMS if named(node.value, (n,))), None)
        if form is None:
            return node
        iterator, size = GENERATOR_FORMS[form]
        parts = subscripts(node)
        if len(parts) not in (1, size) or not all(map(is_none, parts[1:])):
            sent = ", None" * (size - 1)
            raise error_at(
                node,
                Code.INVALID_TYPE_FORM,
                "a generator here takes nothing through `send` and returns nothing",
                help_only(f"write `{form}[T{sent}]` or `{iterator}[T]`"),
            )
        return placed(ast.Subscript(placed(ast.Name(iterator, ast.Load()), node.value), parts[0], ast.Load()), node)


def drop_docstrings(tree: ast.Module) -> None:
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef | ast.FunctionDef) and is_docstring(node.body[0]):
            node.body = node.body[1:] or [placed(ast.Pass(), node.body[0])]


def validate(
    tree: ast.Module, errors: Diagnostics, executable: bool = True, serves: bool = False, top: int | None = None
) -> Module:
    constants = MathConstants()
    constants.visit(tree)
    NegativeLiterals().visit(tree)
    with errors.within():
        validate_text(tree)
    line = import_line(tree) if top is None else top
    module = Module(
        [],
        [],
        False,
        False,
        {},
        import_line=line,
        executable=executable,
        shared=settle_classes(tree, errors),
        rebound=declared_globals(tree),
    )
    names: set[str] = set()
    drop_docstrings(tree)
    with errors.within():
        module.thrown = lower_exception_classes(tree)
    for position, node in enumerate(tree.body):
        with errors.within():
            names |= top_level_item(node, module, tree, position)
    if constants.used and not module.math:
        fix = Fix("add `import math`", Applicability.SAFE, (inserted(module.import_line, "import math\n"),))
        with errors.within():
            raise error_at(
                constants.used[0],
                Code.MISSING_IMPORT,
                f"`math.{constants.used[0].attr}` is used without `import math`",
                fix,
            )
    errors.abort_if_errors()
    settle_datetimes(tree, module, names, errors)
    with errors.within():
        module.guard = validate_guards(tree, executable and not serves and any(f.name == "main" for f in module.funcs))
    with errors.within():
        validate_exception_names(module)
    with errors.within():
        validate_async_entry(tree, module)
    with errors.within():
        validate_exports(tree, module)
    with errors.within():
        validate_imported_names(tree, names, module)
    with errors.within():
        GeneratorTypes().visit(tree)
    with errors.within():
        validate_type_names(module)
    with errors.within():
        validate_context_imports(module, names)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            with errors.within():
                validate_generator(node, names, module.import_line)
    for func in [*module.funcs, *methods_of(module.classes)]:
        for node in nested_functions(func):
            with errors.within():
                validate_plain_function(node)
    module.postponed = "annotations" in names
    if not module.postponed and not serves:
        with errors.within():
            validate_annotation_order(tree)
    with errors.within():
        validate_order(tree, module.values, module.setup)
    bind_protocols(tree, module, errors)
    errors.abort_if_errors()
    if module.setup:
        module.funcs.append(module_value_function([node for _, node in module.setup]))
    return module


def settle_datetimes(tree: ast.Module, module: Module, names: set[str], errors: Diagnostics) -> None:
    module.temporal = frozenset(names & EXPORTS)
    with errors.within():
        validate_datetime_import(tree, module)
    errors.abort_if_errors()
    normalize(tree, module.datetime, module.temporal)


def validate_datetime_import(tree: ast.Module, module: Module) -> None:
    if not module.datetime or "datetime" not in module.temporal:
        return
    node = next(n for n in tree.body if isinstance(n, ast.ImportFrom) and any(a.name == "datetime" for a in n.names))
    raise error_at(
        node,
        Code.NAME_CONFLICT,
        "`datetime` is both the module and the class here, and `datetime.datetime` cannot tell them apart",
        help_only("import only the module and write `datetime.datetime`, or import only the classes"),
    )


def first_statement(tree: ast.Module, skipped: Callable[[ast.stmt], bool]) -> int:
    rest = [node for node in tree.body if not skipped(node) and not inside_library(node)]
    return (
        min([rest[0].lineno, *(d.lineno for d in getattr(rest[0], "decorator_list", []))]) if rest else end_line(tree)
    )


def is_future_import(node: ast.stmt) -> bool:
    return isinstance(node, ast.ImportFrom) and node.module == "__future__"


def future_fix(line: int) -> Fix:
    return Fix(FUTURE_HELP, Applicability.SAFE, (inserted(line, FUTURE_IMPORT + "\n"),))


def import_line(tree: ast.Module) -> int:
    return first_statement(tree, lambda node: is_docstring(node) or is_future_import(node))


def top_level_item(node: ast.stmt, module: Module, tree: ast.Module, position: int) -> set[str]:
    if isinstance(node, ast.ImportFrom) and is_allowed_import(node):
        return {a.name for a in node.names}
    if isinstance(node, ast.Import | ast.ImportFrom) and imported(node) not in (*IMPORTED_MODULES, *SYSTEM_MODULES):
        raise unavailable_import(node, tree)
    if not is_main_guard(node):
        top_level(node, module, position)
    return set()


SETUP_STATEMENTS = (
    ast.If,
    ast.For,
    ast.While,
    ast.With,
    ast.Try,
    ast.Match,
    ast.Expr,
    ast.AugAssign,
    ast.Assert,
    ast.Delete,
    ast.Raise,
    ast.Pass,
)


def declared_globals(tree: ast.Module) -> set[str]:
    named = global_names(ast.walk(tree))
    loading = [n for n in tree.body if isinstance(n, SETUP_STATEMENTS)]
    steps = [n for top in loading for n in ast.walk(top) if isinstance(n, ast.AugAssign)]
    return named | {n.target.id for n in steps if isinstance(n.target, ast.Name)}


def is_setup(node: ast.stmt) -> bool:
    return stores_part(node) if isinstance(node, ast.Assign) else isinstance(node, SETUP_STATEMENTS)


def top_level(node: ast.stmt, module: Module, position: int) -> None:
    named = constant(node)
    if declares_type(node, module):
        return
    if isinstance(node, ast.Assign) and named is not None and calls_type_var(named[1].value):
        validate_type_var(node, named[0], module)
    elif declares_exports(node) and named is not None:
        module.exports = export_names(node, named[1].value, module.exports)
    elif named is not None and is_logger(named[1].value):
        declare_logger(node, named[0], named[1], module)
    elif named is not None and (builds_value(named[1].value, module) or named[0] in module.rebound):
        declare_value(node, named[0], named[1], module.constants, module.values)
        module.setup.append((position, module.values[named[0]]))
    elif named is not None:
        validate_constant(node, named[0], named[1], module)
    elif isinstance(node, ast.ClassDef):
        top_class(node, module)
    elif isinstance(node, ast.FunctionDef):
        validate_plain_function(node, module.executable)
        module.funcs.append(node)
    elif imported(node) in (*IMPORTED_MODULES, *SYSTEM_MODULES):
        import_module(str(imported(node)), module)
    else:
        top_level_statement(node, module, position)


def top_level_statement(node: ast.stmt, module: Module, position: int) -> None:
    if not is_setup(node):
        raise error_at(node, Code.INVALID_TOP_LEVEL, TOP_LEVEL_SHAPE)
    if not is_docstring(node):
        module.setup.append((position, node))


def import_module(name: str, module: Module) -> None:
    if name in SYSTEM_MODULES:
        module.systems.add(name)
    if name in IMPORTED_MODULES:
        setattr(module, name, True)


def is_logger(value: ast.expr) -> bool:
    return isinstance(value, ast.Call) and dotted(value.func) == "logging.getLogger"


def declare_logger(node: ast.stmt, name: str, value: Constant, module: Module) -> None:
    call = value.value
    assert isinstance(call, ast.Call)
    if "logging" not in module.systems:
        fix = Fix("add `import logging`", Applicability.SAFE, (inserted(module.import_line, "import logging\n"),))
        raise error_at(call.func, Code.MISSING_IMPORT, "`logging.getLogger` is used without `import logging`", fix)
    if name in module.constants or name in module.values or name in module.loggers or name in module.definitions():
        raise already_named(node, name, "logger")
    if value.annotation is not None and dotted(value.annotation) != "logging.Logger":
        raise error_at(value.annotation, Code.INVALID_CONSTANT, "a logger is annotated `logging.Logger` or not at all")
    module.loggers[name] = logger_name(call, module.executable)


def declares_type(node: ast.stmt, module: Module) -> bool:
    alias, made = declared_alias(node), new_type_call(node)
    value = constant(node)
    if alias is None and value is not None and isinstance(node, ast.Assign):
        alias = (value[0], value[1].value, False) if is_type_form(value[1].value, module.known_types()) else None
    found = alias or made
    if found is None:
        return False
    name = found[0]
    if name in module.type_names() or name in module.constants:
        raise already_named(node, name, "type")
    if alias is not None:
        validate_alias(node, *alias, module)
    elif made is not None:
        validate_new_type(*made, module)
    return True


def validate_alias(node: ast.stmt, name: str, value: ast.expr, generic: bool, module: Module) -> None:
    variables = [n for n in ast.walk(value) if named(n, module.type_vars)]
    if generic or variables:
        raise error_at(
            variables[0] if variables else node,
            Code.INVALID_GENERIC,
            f"`{name}` would be a generic alias, which typethon does not support yet",
            help_only("write the type out where it is used"),
        )
    module.aliases[name] = value


def validate_new_type(name: str, call: ast.Call, module: Module) -> None:
    if len(call.args) != 2 or call.keywords or string_literal(call.args[0]) != name:
        raise error_at(
            call,
            Code.INVALID_TYPE_FORM,
            f'`NewType` takes the name of the variable and its base type, as `{name} = NewType("{name}", int)`',
        )
    module.new_types[name] = call


def validate_type_names(module: Module) -> None:
    taken = module.definitions() | set(module.constants) | set(module.bases())
    for name, value in {**module.aliases, **module.new_types}.items():
        if name in taken:
            raise already_named(value, name, "type")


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


def bind_protocols(tree: ast.Module, module: Module, errors: Diagnostics) -> None:
    markers = module.markers
    if not markers.protocols:
        return
    owners = [c for c in module.classes if c.name not in markers.protocols]
    for func in [*module.funcs, *methods_of(owners)]:
        protocol_parameters(func, markers.protocols, module.type_vars)
    for use in protocol_misuse(tree, markers.protocols):
        with errors.within():
            raise error_at(
                use,
                Code.INVALID_TYPE_FORM,
                f"`{use.id}` is a protocol: it is the type of a parameter, or a base that says a class fits it",
                help_only("for a list of mixed classes, write an abstract base class and subclass it"),
            )


def top_class(node: ast.ClassDef, module: Module) -> None:
    if is_enum(node) or is_record(node):
        if node.name in module.definitions():
            raise already_named(node, node.name, "enum" if is_enum(node) else "NamedTuple")
        if is_enum(node):
            module.enums[node.name] = validate_enum(node)
        else:
            module.records[node.name] = validate_record(node)
        return
    protocol = erase_markers(node, {c.name: c for c in module.classes}, module.markers)
    if takes_type_variables(node):
        validate_generic_class(node, module)
        plain_class(node, module, protocol)
    elif node.bases and not subclass(node, module):
        validate_exception(node, module.bases())
        module.exceptions.append(node)
    else:
        if node.bases:
            validate_base(node, module)
        plain_class(node, module, protocol)


def plain_class(node: ast.ClassDef, module: Module, protocol: bool) -> None:
    validate_class(node, protocol)
    validate_class_constants(node, module)
    module.classes.append(node)


def validate_base(node: ast.ClassDef, module: Module) -> None:
    validate_mixins(node, {c.name for c in module.classes} - set(module.generic_classes))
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
            f"a class that extends `{source_text(extended[0])}` is generic in the type variables it names, "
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
    items = listed_items(value)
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


def annotations(tree: ast.AST) -> list[ast.expr]:
    found = type_annotations(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign) and is_field_call(node.value):
            found.append(node.value)
        if isinstance(node, ast.FunctionDef | ast.ClassDef):
            found += node.decorator_list
        if isinstance(node, ast.ClassDef):
            found += node.bases
    return found


def missing_import(node: ast.AST, module: str, name: str, line: int) -> CompileError:
    statement = f"from {module} import {name}"
    fix = Fix(f"add `{statement}`", Applicability.SAFE, (inserted(line, statement + "\n"),))
    return error_at(node, Code.MISSING_IMPORT, f"`{name}` is used without an import", fix)


def validate_imported_names(tree: ast.Module, names: set[str], module: Module) -> None:
    used = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id in DECIMAL_NAMES]
    spelled = [*annotations(tree), *module.aliases.values(), *module.new_types.values(), *module.markers.erased, *used]
    check_imported_names(spelled, names, module.import_line)


def check_imported_names(spelled: list[ast.expr], names: set[str], line: int) -> None:
    for part in (n for e in spelled for n in ast.walk(e)):
        if isinstance(part, ast.Name) and part.id in IMPORTED_NAMES and part.id not in names:
            raise missing_import(part, IMPORTED_NAMES[part.id], part.id, line)


def validate_context_imports(module: Module, names: set[str]) -> None:
    check_context_imports(module.funcs, names, module.import_line)


def check_context_imports(funcs: list[ast.FunctionDef], names: set[str], line: int) -> None:
    for func in funcs:
        for check, word in ((is_context_manager, "contextmanager"), (is_async_context_manager, "asynccontextmanager")):
            if check(func) and word not in names:
                raise missing_import(func.decorator_list[0], "contextlib", word, line)


def is_callable(annotation: ast.expr | None) -> TypeGuard[ast.Subscript]:
    return isinstance(annotation, ast.Subscript) and named(annotation.value, ("Callable",))


def iterated_type(returns: ast.expr | None, asynchronous: bool = False) -> ast.expr | None:
    if isinstance(returns, ast.Subscript) and named(returns.value, (ITERATORS[asynchronous],)):
        return returns.slice
    return None


def yields(node: ast.FunctionDef) -> bool:
    return has_yield(own_nodes(node))


ITERATORS = {False: "Iterator", True: "AsyncIterator"}
WIDER_ITERATORS = ("Iterable", "Generator", "AsyncIterable", "AsyncGenerator")


def yielded_part(returns: ast.expr) -> ast.expr:
    if not isinstance(returns, ast.Subscript) or not named(returns.value, WIDER_ITERATORS):
        return returns
    given = returns.slice
    return given.elts[0] if isinstance(given, ast.Tuple) and given.elts else given


def validate_generator(node: ast.FunctionDef, names: set[str], line: int) -> None:
    returns = node.returns
    if returns is None:
        return
    asynchronous = is_coroutine(node)
    iterator = ITERATORS[asynchronous]
    item = iterated_type(unquoted(returns), asynchronous)
    if item is not None and not yields(node):
        raise error_at(
            returns,
            Code.INVALID_GENERATOR,
            f"`{node.name}` returns an iterator but has no `yield`",
            help_only("an iterator comes only from calling a function that yields"),
        )
    if item is not None or not yields(node):
        return
    edits = [replaced(returns, f"{iterator}[{source_text(yielded_part(returns))}]")]
    if iterator not in names:
        edits.append(inserted(line, f"from collections.abc import {iterator}\n"))
    fix = Fix(f"annotate it `{iterator}[...]` of the type it yields", Applicability.UNSAFE, tuple(edits))
    what = "an async iterator" if asynchronous else "an iterator"
    raise error_at(returns, Code.INVALID_GENERATOR, f"`{node.name}` has `yield`, so calling it gives {what}", fix)


def eager_annotations(node: ast.stmt) -> list[ast.expr]:
    if isinstance(node, ast.ClassDef):
        return [e for item in node.body for e in eager_annotations(item)]
    if isinstance(node, ast.FunctionDef):
        return [e for e in annotations(node.args) if e is not None] + ([node.returns] if node.returns else [])
    return [node.annotation] if isinstance(node, ast.AnnAssign) else []


def validate_annotation_order(tree: ast.Module) -> None:
    later = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
    for node in tree.body:
        library = node.lineno < 1
        for part in (n for e in eager_annotations(node) for n in ast.walk(e)):
            if named(part, later) and not library:
                line = first_statement(tree, is_docstring)
                fix = future_fix(line)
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


def validate_constant(node: ast.stmt, name: str, value: Constant, module: Module) -> None:
    constants = module.constants
    if name in constants or name in module.values:
        raise error_at(
            node, Code.NAME_CONFLICT, f"`{name}` is already a module constant", help_only("bind each constant once")
        )
    validate_constant_value(value, {*constants, *module.new_types}, "a module constant")
    constants[name] = value


def validate_constant_value(
    value: Constant, known: Container[str], what: str, earlier: str = "earlier module constants"
) -> None:
    none = next((part for part in ast.walk(value.value) if is_none(part)), None)
    if none is not None:
        raise error_at(none, Code.INVALID_CONSTANT, f"{what} cannot be None")
    validate_constant_shape(value.value, known, what, earlier)


def validate_class_constants(node: ast.ClassDef, module: Module) -> None:
    known = {*module.constants, *module.new_types}
    taken = {f.name for f in methods_of([node])} | {field_name(i) for i in node.body if is_field(i)}
    for _, item, name, value in attributes_of(node):
        if name in taken:
            raise error_at(item, Code.NAME_CONFLICT, f"`{node.name}` already has `{name}`")
        validate_constant_value(value, known, "a class constant", "constants defined earlier")
        known.add(name)
        taken.add(name)


def is_frozen_call(e: ast.expr) -> TypeGuard[ast.Call]:
    return calls_builtin(e, "frozenset") and not e.keywords and len(e.args) <= 1


def held_constants(value: ast.expr, wrappers: Container[str]) -> list[ast.expr] | None:
    wraps = isinstance(value, ast.Call) and named(value.func, wrappers) and len(value.args) == 1 and not value.keywords
    if wraps or is_frozen_call(value):
        assert isinstance(value, ast.Call)
        return [item for arg in value.args for item in display_items(arg) or [arg]]
    return None


def builds_value(value: ast.expr, module: Module) -> bool:
    items = held_constants(value, module.new_types)
    if items is not None:
        return any(builds_value(item, module) for item in items)
    return builds_at_start(value, CONSTANT_PARTS, module.values)


def validate_constant_shape(
    value: ast.expr, known: Container[str], what: str, earlier: str = "earlier module constants"
) -> None:
    items = held_constants(value, known)
    if items is not None:
        for item in items:
            validate_constant_shape(item, known, what, earlier)
        return
    for part in ast.walk(value):
        unknown = isinstance(part, ast.expr) and free_name(part, known)
        operator = getattr(part, "op", None)
        if not isinstance(part, CONSTANT_PARTS) or unknown or (operator and type(operator) not in CONSTANT_OPERATORS):
            raise error_at(
                part,
                Code.INVALID_CONSTANT,
                f"{what} is built from literals, operators, tuples and {earlier}",
            )


def subclass(node: ast.ClassDef, module: Module) -> bool:
    return named_base(node.bases[0]) in {c.name for c in module.classes}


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
    return plain_names(names)


def validate_exception_names(module: Module) -> None:
    taken = module.definitions() | set(module.constants) | set(module.values)
    for node in module.exceptions:
        if node.name in taken:
            raise already_named(node, node.name, "exception")


def raised(s: ast.Raise) -> tuple[str, ast.expr | None]:
    assert s.exc is not None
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


def collected(e: Comprehension) -> ast.expr:
    if isinstance(e, ast.DictComp):
        return placed(ast.Tuple([e.key, e.value], ast.Load()), e.key)
    return e.elt


def folded(e: ast.expr) -> bool:
    return all(isinstance(n, (*LITERAL_PARTS, ast.unaryop, ast.operator)) for n in ast.walk(e))


def frozen_displays(root: ast.AST) -> set[ast.Set]:
    return {n for n in ast.walk(root) if isinstance(n, ast.Set) and len(n.elts) >= 3 and all(map(folded, n.elts))}


def validate_async_entry(tree: ast.Module, module: Module) -> None:
    guard = next((n for n in tree.body if is_main_guard(n)), None)
    module.async_entry = guard is not None and any(
        isinstance(s, ast.Expr) and run_target(s.value) is not None for s in guard.body
    )
    if module.async_entry and not module.asyncio:
        fix = Fix("add `import asyncio`", Applicability.SAFE, (inserted(module.import_line, "import asyncio\n"),))
        raise error_at(guard or tree, Code.MISSING_IMPORT, "`asyncio.run` is used without `import asyncio`", fix)


def nested_functions(func: ast.FunctionDef) -> list[ast.FunctionDef]:
    return [n for n in ast.walk(func) if isinstance(n, ast.FunctionDef) and n is not func]


def validate_plain_function(node: ast.FunctionDef, inferring: bool = False) -> None:
    if node.decorator_list and not (is_context_manager(node) or is_async_context_manager(node)):
        raise error_at(node, Code.UNSUPPORTED_SYNTAX, "function decorators are not supported")
    validate_function(node, inferring=inferring and not node.decorator_list)


def stored_roots(targets: list[ast.expr]) -> set[str]:
    return {root.id for t in targets if isinstance(root := access_path(t)[0], ast.Name)}


def index_names(targets: list[ast.expr]) -> set[str]:
    subscripts = [n for t in targets for n in ast.walk(t) if isinstance(n, ast.Subscript)]
    return {n.id for sub in subscripts for n in ast.walk(sub.slice) if isinstance(n, ast.Name)}
