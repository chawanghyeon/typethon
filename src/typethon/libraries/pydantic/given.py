import ast
from collections.abc import Iterator, Mapping

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Fix, error_at, help_only, replaced
from typethon.libraries.pydantic.fields import SECRET, ModelDecl, core_of
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import named
from typethon.syntax.names import names_within
from typethon.syntax.walk import walk


def changed_again(decl: ModelDecl, decls: Mapping[str, ModelDecl]) -> str | None:
    reached = [decl]
    for held in reached:
        for f in held.fields:
            secret = named(core_of(f.annotation)[0], (SECRET,))
            if secret or f.exclude or f.name in held.serializers or f.alias is not None:
                return f"would lose `{held.name}.{f.name}`"
            inner = [decls[n.id] for n in names_within(f.annotation) if n.id in decls]
            reached += [d for d in inner if d not in reached]
        if held.validators or held.model_validators or held.before_models:
            return f"would run the checks of `{held.name}` twice"
        if held.whole is not None:
            return f"would lose the values of `{held.name}`"
        if held.tracked:
            return f"would lose which fields of `{held.name}` were given"
    return None


def as_values(e: ast.expr, decls: Mapping[str, ModelDecl]) -> str | None:
    name = called_name(e)
    if not isinstance(e, ast.Call) or name not in (*decls, SECRET):
        return None if any(called_name(n) in decls for n in walk(e) if isinstance(n, ast.expr)) else source_text(e)
    if name == SECRET:
        return source_text(e.args[0]) if len(e.args) == 1 else None
    if e.args or any(kw.arg is None for kw in e.keywords):
        return None
    parts = [(kw.arg, as_values(kw.value, decls)) for kw in e.keywords]
    if any(text is None for _, text in parts):
        return None
    return "{" + ", ".join(f'"{key}": {text}' for key, text in parts) + "}"


def given_models(e: ast.expr, decls: Mapping[str, ModelDecl]) -> Iterator[tuple[ast.expr, ModelDecl]]:
    name = called_name(e)
    if name is not None and name in decls:
        yield e, decls[name]
        return
    held = e.values if isinstance(e, ast.Dict) else e.elts if isinstance(e, ast.List | ast.Tuple) else []
    for part in held:
        yield from given_models(part, decls)


def refuse_models(node: ast.Call, decls: Mapping[str, ModelDecl]) -> None:
    outer = decls.get(called_name(node) or "")
    if outer is None or outer.kind is None:
        return
    for kw in node.keywords:
        for made, decl in given_models(kw.value, decls):
            reason = changed_again(decl, decls)
            if reason is None:
                continue
            values = as_values(made, decls)
            message = f"`{outer.name}` reads `{kw.arg}` again from its values, so a finished `{decl.name}` {reason}"
            fix = help_only(f"give its values as a dict: `{kw.arg}={{...}}`")
            if values is not None:
                text = f"give its values: `{values}`"
                fix = Fix(text, Applicability.UNSAFE, (replaced(made, values),))
            raise error_at(made, Code.INVALID_ARGUMENT_TYPE, message, fix)
