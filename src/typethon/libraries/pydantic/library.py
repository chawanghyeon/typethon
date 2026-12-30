import ast

from typethon.libraries.json.forms import ANY
from typethon.libraries.json.support import MODELS
from typethon.libraries.pydantic.crossing import Patterns
from typethon.libraries.pydantic.email_prelude import NATIVES as MAILBOXES
from typethon.libraries.pydantic.email_prelude import lower_emails
from typethon.libraries.pydantic.email_tables import EMAIL, EMAIL_CHECK, EMAIL_TEXT, email_classes, host_letters
from typethon.libraries.pydantic.fields import DEFAULT, ModelKind, ModelKinds
from typethon.libraries.pydantic.finish import finish_models
from typethon.libraries.pydantic.imports import refuse_typed_dicts, unalias_pydantic
from typethon.libraries.pydantic.limits import KINDS, is_bound, limited_names, limited_type
from typethon.libraries.pydantic.raw import (
    INPUT,
    OUTPUT,
    READ,
    before_names,
    given_input,
    given_output,
    read_check,
    read_field,
)
from typethon.libraries.pydantic.rewrite import GIVEN_FIELDS, Models, lower_models
from typethon.libraries.pydantic.schemas import fill_schemas
from typethon.libraries.pydantic.source import FILL_FIELD, FILL_GIVEN
from typethon.libraries.pydantic.source import NATIVES as PATTERNS
from typethon.libraries.pydantic.tagged_items import mark_tagged
from typethon.libraries.pydantic.types import CONSTRUCTORS
from typethon.libraries.pydantic.url_prelude import NATIVES as ADDRESSES
from typethon.libraries.pydantic.url_prelude import OPTIONAL, lower_urls
from typethon.libraries.pydantic.url_types import BASES, DERIVED, NORMAL_FORMS, WEB_URL
from typethon.libraries.pydantic.v1 import lower_v1
from typethon.libraries.pydantic.v1_imports import refuse_older
from typethon.libraries.re.matcher import matcher, reads_unicode, words_table
from typethon.libraries.re.regex_compile import Regex
from typethon.middle.library import (
    Derived,
    Emitted,
    Expansion,
    Header,
    Libraries,
    Library,
    Phase,
    Picked,
    Stage,
    Support,
    Variant,
)
from typethon.middle.literal_calls import LiteralCalls
from typethon.middle.program import Program
from typethon.middle.types import BYTES
from typethon.syntax.expressions import named

NAME = "pydantic"
TABLES = "tt_model_unicode_tables"
MATCHES = "tt_model_matches"
EMAILS = "email addresses"
TAKERS = ("AliasChoices", "Field", "StringConstraints", "UrlConstraints", *CONSTRUCTORS)
SCHEMA_DISPLAYS = frozenset(("examples", "json_schema_extra"))


def pattern_case(k: int, regex: Regex) -> str:
    more = TABLES if regex.unicode else "NULL"
    return f"case {k}: return tt_regex_search(tt_model_code_{k}, {more}, s->ptr, s->len);"


def support(emitted: Emitted) -> Support:
    if not isinstance(emitted.kept, Patterns) or MATCHES not in emitted.called:
        return Support()
    patterns = emitted.kept.regexes
    codes = [words_table(f"tt_model_code_{k}", regex.code) for k, regex in enumerate(patterns)]
    cases = " ".join(pattern_case(k, regex) for k, regex in enumerate(patterns))
    body = f"(void)line; switch (id) {{ {cases} default: return false; }}"
    matches = f"static bool {MATCHES}(int64_t id, tt_str *s, int line) {{ {body} }}"
    return Support([*matcher(TABLES, reads_unicode(patterns)), *codes, matches])


def kinds_of(expansion: Expansion) -> ModelKinds:
    return ModelKinds(tuple(k for k in expansion.libraries.extensions(NAME) if isinstance(k, ModelKind)))


def unalias(tree: ast.Module, expansion: Expansion) -> None:
    refuse_older(tree, expansion.errors)
    unalias_pydantic(tree, expansion.errors, kinds_of(expansion).modules)


def lower_older(tree: ast.Module, expansion: Expansion) -> None:
    kinds = kinds_of(expansion)
    if any(isinstance(node, ast.ImportFrom) and node.module in kinds.modules for node in tree.body):
        lower_v1(tree, expansion.errors, kinds.roots)
        expansion.errors.settle(tree)


def refuse(tree: ast.Module, expansion: Expansion) -> None:
    refuse_typed_dicts(tree, expansion.typed_dicts, expansion.errors, kinds_of(expansion).roots)
    expansion.errors.settle(tree)


def take_emails(tree: ast.Module, expansion: Expansion) -> None:
    if lower_emails(tree):
        expansion.needs.add(EMAILS)


def limit_items(tree: ast.Module, expansion: Expansion) -> None:
    found = {name: limited_type(name) for name in sorted(limited_names(tree))}
    if found:
        held = Library("$limits", hidden=found, unchanging=tuple(found))
        expansion.libraries = Libraries((*expansion.libraries.known, held))
        expansion.errors.shown |= {name: t.name for name, t in found.items()}


def lower(tree: ast.Module, expansion: Expansion) -> None:
    models = lower_models(tree, expansion.errors, GIVEN_FIELDS in expansion.needs, kinds_of(expansion))
    expansion.kept[NAME] = models
    limit_items(tree, expansion)
    expansion.makers |= dict.fromkeys(models.decls, NAME)
    expansion.called |= {f"{d.name}.{m}" for d in models.decls.values() for m in (*d.read_by_json, *before_names(d))}
    made = [(d.name, f) for d in models.decls.values() for f in d.built_defaults]
    expansion.called |= {f"{name}.{DEFAULT}{f}" for name, f in made}
    expansion.errors.shown |= {f"{name}.{DEFAULT}{f}": f"{name}.{f}" for name, f in made}
    if models.uses_json:
        expansion.needs.add(ANY)


def finish(prog: Program, expansion: Expansion) -> None:
    models = expansion.kept[NAME]
    assert isinstance(models, Models)
    finish_models(prog, models, EMAILS in expansion.needs, expansion.errors)
    fill_schemas(prog, expansion.errors)


LIBRARY = Library(
    NAME,
    {**ADDRESSES, **MAILBOXES, **PATTERNS},
    derived={READ: Derived(read_field, read_check, runs=True)},
    functions={INPUT: given_input, OUTPUT: given_output},
    support=support,
    headers=(
        Header(WEB_URL, needs=(MODELS, NORMAL_FORMS), before=lambda number: host_letters(), late=True),
        Header(EMAIL_TEXT, needs=(WEB_URL,), before=lambda number: email_classes(), late=True),
        Header(EMAIL_CHECK, needs=(EMAIL_TEXT,), late=True),
    ),
    hidden={EMAIL.label: EMAIL},
    unchanging=(EMAIL.label,),
    steady=("host", "port", *(name for name, _ in OPTIONAL)),
    rewritten={NAME: ()},
    fills={FILL_FIELD: "the update of `{}`", FILL_GIVEN: f"`{FILL_GIVEN}{{}}`"},
    stages=(
        Stage(Phase.WRITTEN, unalias),
        Stage(Phase.WRITTEN, lower_older),
        Stage(Phase.NAMED, lambda tree, given: mark_tagged(tree, given.errors)),
        Stage(Phase.ENUMS, lambda tree, given: lower_urls(tree, given.errors)),
        Stage(Phase.TYPED_DICTS, refuse),
        Stage(Phase.TYPED_DICTS, take_emails),
        Stage(Phase.MODELS, lower),
    ),
    finish=finish,
    literal_calls=lambda tree: LiteralCalls(lambda func: named(func, TAKERS), SCHEMA_DISPLAYS, KINDS, is_bound),
    pure=(f"{NAME}.Field",),
    variants={
        "*.model_validate_json": (Variant("*.$model_validate_bytes", 0, "text", Picked.TYPE, (BYTES,)),),
        "TypeAdapter__*_validate_json": (Variant("$TypeAdapter__*_validate_bytes", 0, "text", Picked.TYPE, (BYTES,)),),
    },
    writes=("NameEmail", "SecretStr", "TypeAdapter__*", "ValidationError", "_model_*", *BASES, *DERIVED),
)
