import ast
from collections.abc import Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Diagnostics, Fix, already_named, error_at, help_only, inserted
from typethon.syntax.names import plain_names
from typethon.syntax.statements import caught_classes
from typethon.validate.module import Module


def caught(handler: ast.ExceptHandler, outside: Container[ast.expr] = ()) -> list[str]:
    if handler.type is None:
        raise error_at(
            handler,
            Code.INVALID_EXCEPT,
            "a bare `except:` names no exception",
            Fix(
                "write `except BaseException:`, which catches the same; `except Exception:` catches no exit or Ctrl-C",
                Applicability.SAFE,
                (inserted(handler.lineno, " BaseException", handler.col_offset + len("except")),),
            ),
        )
    names = [n for n in caught_classes(handler) if n not in outside]
    for n in names:
        if not isinstance(n, ast.Name):
            raise error_at(
                n,
                Code.INVALID_EXCEPT,
                "`except` takes an exception class or a tuple of them, as in `except (KeyError, IndexError):`",
            )
    return plain_names(names)


def validate_exception_names(module: Module, errors: Diagnostics) -> None:
    taken = module.definitions() | set(module.constants) | set(module.values)
    for node in module.exceptions:
        if node.name in taken:
            errors.record(already_named(node, node.name, "exception"))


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
        advice = help_only("give the exception class an `__init__` that keeps the other values in fields")
        raise error_at(args[1], Code.INVALID_RAISE, "an exception takes at most one argument, its message", advice)
    return name.id, args[0] if args else None
