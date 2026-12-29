import ast
import re

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.fastapi.params import (
    BODY_KINDS,
    CONSTRAINT_OPTIONS,
    DEPENDS,
    DIGIT_OPTIONS,
    FORM_KINDS,
    GUESSED,
    MARKERS,
    SPECIAL,
    UNSUPPORTED_SPECIAL,
    Callee,
    Definition,
    Function,
    Literals,
    Marker,
    ScopedDependency,
    Unit,
    callee_of,
    check_depends,
    check_options,
    class_signature,
    field_type,
    flag,
    is_complex,
    is_file,
    is_generator,
    is_scalar,
    literal_kind,
    marker,
    model_field,
    own_scopes,
    signature,
    split_annotated,
    text_option,
    uses_scopes,
    written_return,
)
from typethon.libraries.fastapi.web_model import Dependency, ParamKind, RouteParam, Security
from typethon.libraries.json.crossing import ModelField
from typethon.libraries.pydantic.types import expand
from typethon.middle.types import BYTES, ClassT, ListT, OptT, Type, required_type, show
from typethon.syntax.annotation_parts import is_annotated, unquoted
from typethon.syntax.astutil import source_text
from typethon.syntax.expressions import is_ellipsis, is_none
from typethon.syntax.new_nodes import loaded


class Classifier:
    def __init__(self, unit: Unit, path_names: frozenset[str], overrides: dict[str, ast.expr] | None = None) -> None:
        self.unit = unit
        self.path_names = path_names
        self.overrides = overrides or {}
        self.stack: list[str] = []
        self.chain: tuple[str, ...] = ()

    def params(self, node: Definition, receiver: bool = False) -> list[RouteParam]:
        pairs = class_signature(node) if isinstance(node, ast.ClassDef) else signature(node)[1 if receiver else 0 :]
        return [self.param(arg, default) for arg, default in pairs]

    def chosen(
        self, arg: ast.arg, metadata: list[ast.expr], default: ast.expr | None
    ) -> tuple[Marker | None, ast.expr | None]:
        found = [m for m in (marker(e, self.unit) for e in metadata) if m is not None]
        written = None if default is None else marker(default, self.unit)
        if found and written is not None:
            raise error_at(
                arg,
                Code.INVALID_ARGUMENTS,
                f"`{arg.arg}` names its FastAPI marker in `Annotated` and again as its default",
            )
        if written is not None:
            return written, None
        return (found[-1] if found else None), default

    def guessed(self, arg: ast.arg, default: ast.expr | None) -> ast.expr:
        found = None if default is None else marker(default, self.unit)
        if found is None:
            return loaded(literal_kind(default), arg)
        target = None if found.name not in DEPENDS or found.first is None else self.unit.defined(found.first)
        if not isinstance(target, ast.ClassDef):
            raise error_at(
                arg,
                Code.MISSING_ANNOTATION,
                f"`{arg.arg}` needs a type: FastAPI reads where its value comes from in the annotation",
                help_only(f"write the type of `{arg.arg}`, as `{arg.arg}: Annotated[T, {found.name}(...)]`"),
            )
        return loaded(target.name, arg)

    def param(self, arg: ast.arg, default: ast.expr | None) -> RouteParam:
        if arg.annotation is None:
            arg.annotation = self.guessed(arg, default)
            vars(arg)[GUESSED] = True
        base, metadata = split_annotated(arg.annotation, self.unit)
        chosen, plain = self.chosen(arg, metadata, default)
        if chosen is not None and chosen.name in DEPENDS:
            return self.dependency_param(arg, base, chosen, plain)
        special, whole = self.special(arg, base), unquoted(arg.annotation)
        given = whole if is_annotated(whole) else base
        return special if special is not None else self.field_param(arg, given, chosen, plain)

    def special(self, arg: ast.arg, base: ast.expr) -> RouteParam | None:
        name = self.unit.imports.web_name(base)
        if name in UNSUPPORTED_SPECIAL:
            raise error_at(base, Code.UNSUPPORTED_SYNTAX, f"`{name}` parameters are not supported yet")
        if name not in SPECIAL:
            return None
        return RouteParam(arg.arg, SPECIAL[name], ModelField(arg.arg, ClassT(name), arg), scopes=self.chain)

    def is_model(self, t: Type) -> bool:
        inner = t.inner if isinstance(t, OptT) else t
        return isinstance(inner, ClassT) and self.unit.is_model_name(inner.name)

    def kind(self, arg: ast.arg, t: Type, chosen: Marker | None) -> ParamKind:
        in_path = arg.arg in self.path_names
        if chosen is not None:
            kind = MARKERS[chosen.name]
            if in_path != (kind is ParamKind.PATH):
                where = "is in the path, so it is a `Path` parameter" if in_path else "is not in the path of the route"
                raise error_at(arg, Code.INVALID_ARGUMENTS, f"`{arg.arg}` {where}")
            return kind
        if in_path:
            return ParamKind.PATH
        if is_file(t):
            return ParamKind.FILE
        return ParamKind.BODY if is_complex(t) else ParamKind.QUERY

    def default_of(
        self, arg: ast.arg, kind: ParamKind, options: dict[str, ast.expr], plain: ast.expr | None
    ) -> ast.expr | None:
        if "default" in options and plain is not None:
            raise error_at(
                plain, Code.INVALID_ARGUMENTS, f"`{arg.arg}` gives its default in `Annotated` and again as its value"
            )
        given = options.get("default", plain)
        required = given is None or is_ellipsis(given)
        if kind is ParamKind.PATH and not required:
            raise error_at(
                arg, Code.INVALID_ARGUMENTS, f"the path parameter `{arg.arg}` is always given, so it takes no default"
            )
        return None if required else given

    def field_param(self, arg: ast.arg, given: ast.expr, chosen: Marker | None, plain: ast.expr | None) -> RouteParam:
        base, limits = expand(given)
        distinct = self.unit.distinct_in(base)
        if distinct is not None:
            message = f"`{arg.arg}` is a `{distinct.qualified}`, and a request gives a text"
            typed, made = f"{arg.arg}: {distinct.base.name}", f"{distinct.name}({arg.arg})"
            fix = help_only(f"declare `{typed}` and write `{made}` in the function")
            raise error_at(base, Code.INVALID_ARGUMENT_TYPE, message, fix)
        t = field_type(base, self.unit)
        kind = self.kind(arg, t, chosen)
        options = {**limits, **({} if chosen is None else chosen.options)}
        check_options(chosen.name if chosen else kind.value, kind, options)
        check_sizes(required_type(t), kind, options)
        if kind not in BODY_KINDS and not is_scalar(t) and not (chosen is not None and self.is_model(t)):
            raise error_at(
                base,
                Code.INVALID_ARGUMENT_TYPE,
                f"a {kind.value} parameter is a scalar or a list of scalars, so `{source_text(base)}` goes in the body",
            )
        info = model_field(arg, t, kind, options, self.unit)
        info.default = self.default_of(arg, kind, options, plain)
        info.untyped = GUESSED in vars(arg)
        embed = flag(options, "embed", Literals(self.unit), False)
        return RouteParam(arg.arg, kind, info, embed)

    def dependency_param(self, arg: ast.arg, base: ast.expr, chosen: Marker, plain: ast.expr | None) -> RouteParam:
        if plain is not None:
            raise error_at(
                plain,
                Code.INVALID_ARGUMENTS,
                f"`{arg.arg}` has `{chosen.name}` in `Annotated`, so it takes no default value",
            )
        callee = chosen.first if chosen.first is not None else base
        dep = self.dependency(callee, chosen)
        return RouteParam(
            arg.arg, ParamKind.DEPENDS, ModelField(arg.arg, field_type(base, self.unit), arg), depends=dep
        )

    def dependency(self, callee: ast.expr, chosen: Marker, overridable: bool = True) -> ScopedDependency:
        literals = Literals(self.unit)
        check_depends(chosen, literals)
        own = own_scopes(chosen.options, literals)
        target = callee_of(self.unit, callee)
        if target is None:
            raise error_at(
                callee,
                Code.UNSUPPORTED_SYNTAX,
                f"`{source_text(callee)}` is not a function, class, callable object or method of this program; "
                "a security scheme object is not supported yet",
            )
        if target.name in self.stack:
            raise error_at(callee, Code.INVALID_CALL, f"`{target.name}` depends on itself")
        yields = is_generator(target.node)
        if yields and target.receiver:
            raise error_at(target.node, Code.UNSUPPORTED_SYNTAX, "a method used as a dependency does not yield yet")
        outer, self.chain = self.chain, tuple(dict.fromkeys([*self.chain, *own]))
        self.stack.append(target.name)
        params = self.params(target.node, target.receiver)
        found = self.overridden(target, chosen) if overridable else None
        self.stack.pop()
        chain, self.chain = self.chain, outer
        scheme = self.unit.schemes.get(target.name)
        scope = text_option(chosen.options, "scope", literals) or ("request" if yields else "")
        if scope == "lifespan":
            check_lifespan(target, params, found, callee)
        if yields and scope == "request":
            check_ends(target, params)
        return ScopedDependency(
            func=target.name,
            params=params,
            is_async=isinstance(target.node, ast.AsyncFunctionDef),
            yields=yields,
            use_cache=flag(chosen.options, "use_cache", literals, True),
            call=target.call,
            returns=self.returned(target),
            override=found,
            security=Security(scheme, own) if scheme is not None or chosen.name == "Security" else None,
            scopes=chain,
            uses_scopes=bool(own) or scheme is not None or uses_scopes(params),
            lifespan=scope == "lifespan",
            scope=scope,
        )

    def returned(self, target: Callee) -> str | None:
        node = target.node
        return written_return(node) if target.receiver and not isinstance(node, ast.ClassDef) else None

    def overridden(self, target: Callee, chosen: Marker) -> ScopedDependency | None:
        given = self.overrides.get(target.name)
        if given is None:
            return None
        found = self.dependency(given, Marker("Depends", chosen.call, {}, given), False)
        if flat_body(found.params, []):
            raise error_at(given, Code.UNSUPPORTED_SYNTAX, "a function that overrides a dependency reads no body")
        return found


def check_sizes(t: Type, kind: ParamKind, options: dict[str, ast.expr]) -> None:
    if not is_file(t) and not (kind is ParamKind.FILE and t in (BYTES, ListT(BYTES))):
        return
    sizes = ("min_length", "max_length") if isinstance(t, ListT) or t == BYTES else ()
    for name in (*CONSTRAINT_OPTIONS, *DIGIT_OPTIONS):
        if name not in sizes and name in options and not is_none(options[name]):
            raise error_at(
                options[name],
                Code.INVALID_ARGUMENTS,
                f"`{name}` does not apply to {show(t)}",
                help_only("test it in the function, and raise `HTTPException(status_code=422)` there"),
            )


def check_ends(target: Callee, params: list[RouteParam]) -> None:
    for p in params:
        if p.depends is not None and p.depends.scope == "function":
            raise error_at(
                p.info.node,
                Code.INVALID_ARGUMENTS,
                f'`{target.name}` ends after the answer is sent, so it cannot use `{p.name}`, whose `scope="function"` '
                "ends before it",
                help_only(f'give `{target.name}` the scope `"function"` too, or take it from `{p.name}`'),
            )


def check_lifespan(target: Callee, params: list[RouteParam], override: Dependency | None, at: ast.expr) -> None:
    if override is not None:
        raise error_at(
            at, Code.UNSUPPORTED_SYNTAX, f"`{target.name}` runs at startup, before an override of it could be set"
        )
    for p in params:
        if p.depends is None or not p.depends.lifespan:
            raise error_at(
                p.info.node,
                Code.INVALID_ARGUMENTS,
                f'the lifespan dependency `{target.name}` needs `{p.name}` to be a dependency with `scope="lifespan"`',
            )


def route_dependency(
    e: ast.expr, unit: Unit, path_names: frozenset[str], overrides: dict[str, ast.expr] | None = None
) -> ScopedDependency:
    found = marker(e, unit)
    if found is None or found.name not in DEPENDS or found.first is None:
        raise error_at(
            e,
            Code.INVALID_ARGUMENTS,
            "`dependencies` holds `Depends(function)` calls",
            help_only("write `Depends(function)`"),
        )
    return Classifier(unit, path_names, overrides).dependency(found.first, found)


def flat_body(params: list[RouteParam], dependencies: list[Dependency]) -> list[RouteParam]:
    own = [p for p in params if p.kind in BODY_KINDS]
    nested = [q for d in dependencies for q in flat_body(d.params, [])]
    below = [q for p in params if p.depends is not None for q in flat_body(p.depends.params, [])]
    return [*own, *nested, *below]


def embeds_body(fields: list[RouteParam], unit: Unit) -> bool:
    if not fields:
        return False
    if len({f.name for f in fields}) > 1 or fields[0].embed:
        return True
    first = fields[0]
    is_model = isinstance(first.info.type, ClassT) and unit.is_model_name(first.info.type.name)
    return first.kind in FORM_KINDS and not is_model


def path_names_of(template: str) -> frozenset[str]:
    return frozenset(m.group(1) for m in re.finditer(r"\{([^}:]+)(?::[^}]*)?\}", template))


def has_marker(e: ast.expr | None, unit: Unit) -> bool:
    return e is not None and marker(e, unit) is not None


def unmarked(ann: ast.expr, unit: Unit) -> ast.expr:
    base, metadata = split_annotated(ann, unit)
    return base if any(marker(m, unit) is not None for m in metadata) else ann


def touched(arg: ast.arg, default: ast.expr | None, unit: Unit) -> bool:
    if arg.annotation is not None and unmarked(arg.annotation, unit) is not arg.annotation:
        return True
    return has_marker(default, unit)


def placed_by_order(pairs: list[tuple[ast.arg, ast.expr | None]]) -> int:
    first = next((i for i, (_, default) in enumerate(pairs) if default is not None), len(pairs))
    return next((i for i in range(first, len(pairs)) if pairs[i][1] is None), len(pairs))


def rewrite_signature(node: Function, unit: Unit, receiver: bool = False) -> None:
    if node.args.vararg is not None or node.args.kwarg is not None:
        return
    pairs = signature(node)
    kept, rest = (pairs[:1], pairs[1:]) if receiver else ([], pairs)
    if not any(touched(arg, default, unit) for arg, default in rest):
        return
    for arg, _ in rest:
        if arg.annotation is not None:
            arg.annotation = unmarked(arg.annotation, unit)
    plain = [(arg, None if has_marker(default, unit) else default) for arg, default in rest]
    count = placed_by_order(plain[: len(plain) - len(node.args.kwonlyargs)])
    node.args.posonlyargs = []
    node.args.args = [arg for arg, _ in [*kept, *plain[:count]]]
    node.args.defaults = [default for _, default in plain[:count] if default is not None]
    node.args.kwonlyargs = [arg for arg, _ in plain[count:]]
    node.args.kw_defaults = [default for _, default in plain[count:]]
