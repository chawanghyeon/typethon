import ast
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    Diagnostics,
    Edit,
    Fix,
    Span,
    argument_added,
    error_at,
    help_only,
    restore,
    span_of,
    written_before,
)
from typethon.libraries.json.crossing import (
    ComputedField,
    Constraints,
    Model,
    ModelField,
    Serialization,
    crossing,
    hook_names,
)
from typethon.libraries.pydantic.crossing import Patterns, crossing_of
from typethon.libraries.pydantic.fields import (
    ASSIGN_SETTER,
    DATACLASS_MODEL,
    DEFAULT,
    DIGIT_KEYS,
    SERIALIZE,
    ComputedDecl,
    Config,
    FieldDecl,
    ModelDecl,
    SerializerDecl,
    Validator,
    after_validators,
    checked_later,
    checks_default,
    generated_alias,
    later_in,
    raw_validators,
    stage_of,
    typed_validators,
    with_later,
)
from typethon.libraries.pydantic.held_defaults import check_held
from typethon.libraries.pydantic.raw import before_names
from typethon.libraries.pydantic.rewrite import Models
from typethon.libraries.pydantic.source import FILL_FIELD, FILL_GIVEN, effective
from typethon.libraries.pydantic.types import ZONED
from typethon.middle.program import FnDef, Func, Program
from typethon.middle.types import ClassT, DynT, OptT, Type, UnionT, immutable
from typethon.syntax.annotation_parts import parametrized, written_members
from typethon.syntax.astutil import stands_for
from typethon.syntax.calls import has_keyword
from typethon.syntax.made_names import hidden
from typethon.syntax.names import stored_attributes
from typethon.syntax.walk import walk

CHANGED_COPY = "build a changed copy with `model_copy(update={...})`"
UNCHECKED = (FILL_FIELD, FILL_GIVEN, ASSIGN_SETTER, "sqlmodel_update", "$sql_")


def length_limit(f: FieldDecl, key: str) -> int | None:
    value = f.limits.get(key)
    if isinstance(value, float):
        counted = "digits" if key in DIGIT_KEYS else "characters or items"
        raise error_at(f.node, Code.INVALID_ARGUMENT_TYPE, f"`{key}` counts {counted}, so it is an `int`")
    return value


def constraints_of(f: FieldDecl) -> Constraints:
    limit = f.limits.get
    return Constraints(
        limit("gt"),
        limit("ge"),
        limit("lt"),
        limit("le"),
        limit("multiple_of"),
        length_limit(f, "min_length"),
        length_limit(f, "max_length"),
        f.pattern,
        length_limit(f, "max_digits"),
        length_limit(f, "decimal_places"),
        f.discriminator,
        written_members(f.annotation) if f.discriminator else (),
        f.later,
        length_limit(f, ZONED),
    )


def field_info(f: FieldDecl, t: Type) -> ModelField:
    return ModelField(
        f.name,
        t,
        f.node,
        f.alias,
        f.default,
        f.default_factory,
        constraints_of(with_later(f)),
        f.title,
        f.description,
        f.examples,
        f.deprecated,
        f.exclude,
        f.frozen,
        f.serialization_alias,
        strip=f.strip,
        choices=f.choices,
        schema_extra=f.schema_extra,
        enforced=constraints_of(effective(f)) if f.config_limits or later_in(f) else None,
        written=f.written,
    )


def computed_info(prog: Program, owner: str, c: ComputedDecl, config: Config) -> ComputedField:
    func = f"{owner}.{c.name}"
    found = prog.funcs[func]
    alias = c.alias or generated_alias(config, c.name)
    return ComputedField(c.name, func, found.ret, alias, c.title, c.description, found.node.returns)


def validator_names(
    decl: ModelDecl, owner: str, chosen: Callable[[ModelDecl, str], list[Validator]]
) -> dict[str, list[str]]:
    found = {f.name: [v for v in chosen(decl, f.name) if v.later is None] for f in decl.fields}
    return {name: [f"{owner}.{v.name}" for v in called] for name, called in found.items() if called}


def after_steps(decl: ModelDecl, owner: str, f: FieldDecl) -> list[tuple[str | Constraints, int]]:
    def step(v: Validator) -> str | Constraints:
        return f"{owner}.{v.name}" if v.later is None else constraints_of(checked_later(f, v.later))

    return [(step(v), stage_of(decl, f.name, v)) for v in after_validators(decl, f.name)]


def serialization(prog: Program, func: str, written: SerializerDecl) -> Serialization:
    found = prog.funcs[func]
    return Serialization(func, found.ret, found.node.returns, written.json_only, written.inner, written.default)


def model_info(prog: Program, name: str, decl: ModelDecl) -> Model:
    cls = prog.classes[name]
    decl_fields = {f.name: f for f in decl.fields}
    fields = [field_info(f, cls.fields[f.name]) for f in decl.fields if f.name in cls.fields]
    for info in fields:
        info.validate_default = checks_default(decl, decl_fields[info.name])
        written = decl.serializers.get(info.name)
        if written is not None:
            info.serializer = serialization(prog, f"{name}.{SERIALIZE}{info.name}", written)
    config = decl.config
    return Model(
        name,
        list(fields),
        cls.node,
        decl.doc if name == decl.name else None,
        config.extra,
        validator_names(decl, name, after_validators),
        [f"{name}.{m.name}" for m in decl.model_validators],
        validator_names(decl, name, typed_validators),
        [computed_info(prog, name, c, config) for c in decl.computed],
        {f: f"{name}.{DEFAULT}{f}" for f in decl.built_defaults},
        config.populate_by_name,
        config.frozen,
        config.from_attributes,
        config.str_strip_whitespace,
        config.title,
        dataclass=bool(vars(decl.node).get(DATACLASS_MODEL)),
        tracked=decl.tracked,
        json_schema_extra=config.json_schema_extra,
        privates=[field_info(f, cls.fields[f.name]) for f in decl.privates if f.name in cls.fields],
        root=decl.root,
        serializer=None if decl.whole is None else serialization(prog, f"{name}.{SERIALIZE}", decl.whole),
        val_json_bytes=config.val_json_bytes,
        ser_json_bytes=config.ser_json_bytes,
        str_min_length=config.str_min_length,
        str_max_length=config.str_max_length,
        raw_validators=validator_names(decl, name, raw_validators),
        after_steps={f.name: after_steps(decl, name, f) for f in decl.fields},
        before_models=[f"{name}.{made}" for made in reversed(before_names(decl))],
    )


def declared_name(t: Type | None, names: set[str]) -> str | None:
    if isinstance(t, ClassT | DynT):
        base = t.name.partition("[")[0]
        return base if base in names else None
    if isinstance(t, OptT):
        return declared_name(t.inner, names)
    if isinstance(t, UnionT):
        return next((n for m in t.members if (n := declared_name(m, names)) is not None), None)
    return None


def owning_model(prog: Program, node: ast.Attribute, models: Models) -> ModelDecl | None:
    return models.decls.get(declared_name(prog.types.get(node.value), set(models.decls)) or "")


def check_store(prog: Program, node: ast.Attribute, models: Models) -> None:
    decl = owning_model(prog, node, models)
    if decl is None:
        return
    target = decl.by_name(node.attr)
    if any(p.name == node.attr for p in decl.privates):
        return
    if decl.config.frozen or (target is not None and target.frozen):
        raise error_at(
            node,
            Code.INVALID_ASSIGNMENT,
            f"`{decl.name}` is frozen, so pydantic raises `ValidationError` where the program assigns `{node.attr}`",
            help_only(CHANGED_COPY),
        )
    if models.fields_set and decl.tracked and target is not None:
        raise error_at(
            node,
            Code.INVALID_ASSIGNMENT,
            f"assigning `{node.attr}` adds it to `model_fields_set` in pydantic, "
            "which typethon records only when the object is built",
            help_only(CHANGED_COPY),
        )


def check_augmented(prog: Program, node: ast.Attribute, models: Models) -> None:
    decl = owning_model(prog, node, models)
    if decl is not None and decl.config.validate_assignment and decl.by_name(node.attr) is not None:
        message = f"`{node.attr}` is changed in place, which skips the checks of `validate_assignment` in `{decl.name}`"
        raise error_at(node, Code.INVALID_ASSIGNMENT, message, help_only(f"assign `{node.attr}` its new value"))


def with_keyword(node: ast.Call, text: str) -> Edit:
    return written_before(node.keywords[0], f"{text}, ") if node.keywords else argument_added(node, text)


def deep_copied(node: ast.Call) -> Fix:
    return Fix("write `deep=True`, which copies them too", Applicability.UNSAFE, (with_keyword(node, "deep=True"),))


def called_method_of(prog: Program, node: ast.Call, models: Models) -> tuple[ModelDecl, str, str] | None:
    called = prog.calls.get(node)
    owner, _, name = called.name.rpartition(".") if isinstance(called, FnDef) else ("", "", "")
    decl = models.decls.get(owner.partition("[")[0])
    return None if decl is None or name in decl.methods else (decl, owner, name)


def check_dict(node: ast.Call, written: ast.Call, decl: ModelDecl) -> None:
    func = written.func
    if not decl.diverges or not isinstance(func, ast.Attribute):
        return
    before, after = span_of(func.value), span_of(func)
    spot = Span(before.end_line, before.end_col, after.end_line, after.end_col, after.file)
    edits = (Edit(spot, ".model_dump"), with_keyword(written, 'mode="json"'))
    message = f"`dict` of `{decl.name}` keeps a date, set, tuple or enum as an object, which an `Any` does not hold"
    fix = Fix('write `model_dump(mode="json")`, which writes each as JSON', Applicability.UNSAFE, edits)
    raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, fix)


def check_copy(prog: Program, node: ast.Call, models: Models) -> None:
    found, written = called_method_of(prog, node, models), stands_for(node)
    if found is None or not isinstance(written, ast.Call):
        return
    decl, owner, name = found
    if name == "dict":
        check_dict(node, written, decl)
    if name not in ("model_copy", "copy") or has_keyword(written, "deep"):
        return
    if not all(immutable(prog.classes[owner].fields[field]) for field in decl.shares):
        raise error_at(
            node,
            Code.SHARED_REFERENCE,
            f"`{name}` of `{decl.name}` shares its lists, dicts and objects with the copy in pydantic",
            deep_copied(written),
        )


def check_function(prog: Program, func: Func, models: Models) -> None:
    for node in stored_attributes(func.node):
        check_store(prog, node, models)
    for node in walk(func.node):
        if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Attribute):
            check_augmented(prog, node.target, models)
        if isinstance(node, ast.Call):
            check_copy(prog, node, models)


def finish_models(prog: Program, found: Models, emails: bool, errors: Diagnostics) -> None:
    check_stores(prog, found, errors)
    for decl in found.decls.values():
        check_held(prog, decl, errors)
    models: dict[str, Model] = {}
    for name in prog.classes:
        decl = found.decls.get(name.partition("[")[0])
        if decl is not None:
            models[name] = model_info(prog, name, decl)
            prog.classes[name].uncompared.update(filter(hidden, prog.classes[name].fields))
            prog.classes[name].frozen = decl.config.frozen
            prog.classes[name].read_only = {f.name for f in decl.fields if f.frozen}
    prog.kept |= {"json": crossing_of(prog, found, models, emails), "pydantic": Patterns(found.patterns)}
    prog.hooks = tuple(name for m in models.values() for name in hook_names(m))
    prog.shown_as = {name: parametrized(name) for name in models if "[" in name}
    prog.boxings |= {(name, name) for name in prog.open_classes() if name in models}


def check_stores(prog: Program, models: Models, errors: Diagnostics) -> None:
    if not models.decls:
        return
    for func in prog.funcs.values():
        owner, _, method = func.name.rpartition(".")
        made = method.startswith("__init__") and owner.partition("[")[0] in models.decls
        if made or method.startswith(UNCHECKED):
            continue
        with errors.within():
            check_function(prog, func, models)


def check_schema_names(prog: Program, errors: Diagnostics) -> None:
    seen: dict[str, str] = {}
    for name, model in crossing(prog).models.items():
        shown = restore(name, prog.renames)
        if seen.setdefault(shown, name) != name:
            with errors.within():
                raise error_at(
                    model.node,
                    Code.NAME_CONFLICT,
                    f"another model is also named `{shown}`, and the OpenAPI document names a schema by its class name",
                    help_only("rename one of them"),
                )
