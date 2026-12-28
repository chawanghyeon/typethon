import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    Diagnostics,
    Edit,
    Fix,
    Span,
    deleted_lines,
    error_at,
    help_only,
    line_after,
    replaced,
    span_of,
)
from typethon.middle.function_names import UNKNOWN
from typethon.middle.special import BINARY, RETURNS_SELF, UPDATING
from typethon.syntax.annotation_parts import named_base, unquoted
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.expressions import is_none, named, same_expression
from typethon.syntax.flow import may_fall_off
from typethon.syntax.walk import own_nodes
from typethon.validate.class_defaults import classes_below
from typethon.validate.class_shape import members, methods_of
from typethon.validate.module import Module

PLAIN = {UPDATING[op]: name for op, name in BINARY.items()}
SELF_IMPORT = ("typing", "Self")
DEF = len("def ")


def ending_fix(method: ast.FunctionDef, receiver: str) -> Fix:
    assert method.returns is not None
    written = f"return {receiver}"
    return Fix(f"write `{written}` at the end", Applicability.UNSAFE, (line_after(method.body[-1], written),))


def check_receiver(method: ast.FunctionDef, receiver: ast.arg) -> None:
    written = None if receiver.annotation is None else unquoted(receiver.annotation)
    if receiver.annotation is None or not isinstance(written, ast.Subscript) or not named(written.value, ("own",)):
        return
    edit = replaced(receiver.annotation, "inout[Self]")
    raise error_at(
        receiver,
        Code.INVALID_CLASS_DEFINITION,
        f"`{method.name}` changes the object its variable goes on holding, so it cannot take it as `own`",
        Fix("write `inout[Self]`", Applicability.SAFE, (edit,), (SELF_IMPORT, ("typethon", "inout"))),
    )


def check_result(method: ast.FunctionDef, cls: ast.ClassDef, receiver: str) -> None:
    assert method.returns is not None
    result = unquoted(method.returns)
    if named(result, ("Self", UNKNOWN)) or named_base(result) == cls.name:
        return
    annotated = replaced(method.returns, "Self")
    if not is_none(result):
        raise error_at(
            method.returns,
            Code.INVALID_RETURN_TYPE,
            f"`{method.name}` returns `{receiver}`, so its result is `Self`",
            Fix("write `Self`", Applicability.SAFE, (annotated,), (SELF_IMPORT,)),
        )
    ending = ending_fix(method, receiver).edits if may_fall_off(method.body) else ()
    raise error_at(
        method.returns,
        Code.INVALID_RETURN_TYPE,
        f"an augmented assignment gives its variable what `{method.name}` returns, so it returns `{receiver}`",
        Fix(f"write `-> Self` and `return {receiver}`", Applicability.UNSAFE, (annotated, *ending), (SELF_IMPORT,)),
    )


def calls_base(value: ast.expr, name: str) -> bool:
    if not isinstance(value, ast.Call) or not isinstance(value.func, ast.Attribute) or value.func.attr != name:
        return False
    base = value.func.value
    return isinstance(base, ast.Call) and named(base.func, ("super",))


def relatives(cls: ast.ClassDef, classes: list[ast.ClassDef]) -> list[ast.ClassDef]:
    above = [c for c in classes if any(below is cls for below in classes_below(c, classes))]
    return [*above, *classes_below(cls, classes)]


def does_the_same(a: ast.FunctionDef, b: ast.FunctionDef) -> bool:
    names = [[p.arg for p in m.args.args] for m in (a, b)]
    return names[0] == names[1] and same_expression(a.body, b.body)


def new_object_fix(method: ast.FunctionDef, cls: ast.ClassDef, classes: list[ast.ClassDef]) -> Fix:
    plain = PLAIN.get(method.name)
    other = None if plain is None else members(cls).get(plain)
    near = any({plain, method.name} & set(members(c)) for c in relatives(cls, classes))
    if plain is None or near or (other is not None and not does_the_same(other, method)):
        return help_only("write a method with a name of its own, and call it")
    advice = f"an augmented assignment calls `{plain}` where a class has no `{method.name}`"
    if other is None:
        start = method.col_offset + DEF
        name = Span(method.lineno, start, method.lineno, start + len(method.name), span_of(method).file)
        return Fix(f"name it `{plain}`: {advice}", Applicability.UNSAFE, (Edit(name, plain),))
    if span_of(other) == span_of(method):
        return help_only(f"leave it out: {advice}")
    return Fix(f"leave it out: {advice}", Applicability.UNSAFE, (deleted_lines(method),))


def check_returned(method: ast.FunctionDef, cls: ast.ClassDef, node: ast.Return, classes: list[ast.ClassDef]) -> None:
    receiver = method.args.args[0].arg
    value, written = node.value, f"return {receiver}"
    if named(value, (receiver,)):
        return
    if value is None or is_none(value):
        raise error_at(
            node,
            Code.INVALID_RETURN_TYPE,
            f"an augmented assignment gives its variable what `{method.name}` returns, here None",
            Fix(f"write `{written}`", Applicability.UNSAFE, (replaced(node, written),)),
        )
    if calls_base(value, method.name):
        both = f"{source_text(value)}; {written}"
        raise error_at(
            node,
            Code.INVALID_RETURN_TYPE,
            f"`{method.name}` ends in `{written}`, and calls the method of its base in a statement before it",
            Fix(f"write `{both}`", Applicability.SAFE, (replaced(node, both),)),
        )
    raise error_at(
        node,
        Code.INVALID_RETURN_TYPE,
        f"`{method.name}` changes the object and returns `{receiver}`, not another object",
        new_object_fix(method, cls, classes),
    )


def lower_update(method: ast.FunctionDef, cls: ast.ClassDef, classes: list[ast.ClassDef]) -> None:
    receiver = method.args.args[0]
    check_receiver(method, receiver)
    check_result(method, cls, receiver.arg)
    returned = [n for n in own_nodes(method) if isinstance(n, ast.Return)]
    for node in returned:
        check_returned(method, cls, node, classes)
    if may_fall_off(method.body):
        raise error_at(
            method,
            Code.INVALID_RETURN_TYPE,
            f"`{method.name}` can end without `return {receiver.arg}`, which leaves None in the variable",
            ending_fix(method, receiver.arg),
        )
    for node in returned:
        node.value = None
    assert method.returns is not None
    method.returns = placed(ast.Constant(None), method.returns)
    vars(method)[RETURNS_SELF] = True


def lower_updates(module: Module, errors: Diagnostics) -> None:
    for cls in module.classes:
        for method in methods_of([cls]):
            if method.name in UPDATING.values():
                with errors.within():
                    lower_update(method, cls, module.classes)
    module.settle(errors)
