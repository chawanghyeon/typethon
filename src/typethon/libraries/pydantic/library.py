from dataclasses import dataclass

from typethon.codegen.c_types import ctype
from typethon.codegen.headers import WEBURL, header
from typethon.codegen.intrinsics import c_string
from typethon.libraries.json.crossing import Crossing, Form, Model
from typethon.libraries.pydantic.dump_specs import definitions
from typethon.libraries.pydantic.email_prelude import NATIVES as MAILBOXES
from typethon.libraries.pydantic.email_tables import email_definitions
from typethon.libraries.pydantic.rewrite import Models
from typethon.libraries.pydantic.source import NATIVES as PATTERNS
from typethon.libraries.pydantic.url_prelude import NATIVES as ADDRESSES
from typethon.libraries.pydantic.url_types import is_url, rule_of
from typethon.libraries.re.matcher import matcher, reads_unicode, words_table
from typethon.libraries.re.regex_compile import Regex
from typethon.middle.library import Emitted, Library, Support
from typethon.middle.program import Program
from typethon.middle.types import EMAIL, NAME_EMAIL, ClassT

TABLES = "tt_model_unicode_tables"
MATCHES = "tt_model_matches"
SECRET = ClassT("SecretStr")


@dataclass(frozen=True)
class Patterns:
    regexes: list[Regex]


def pattern_case(k: int, regex: Regex) -> str:
    more = TABLES if regex.unicode else "NULL"
    return f"case {k}: return tt_regex_search(tt_model_code_{k}, {more}, s->ptr, s->len);"


def support(emitted: Emitted) -> Support:
    if not isinstance(emitted.kept, Patterns) or MATCHES not in emitted.text:
        return Support()
    patterns = emitted.kept.regexes
    codes = [words_table(f"tt_model_code_{k}", regex.code) for k, regex in enumerate(patterns)]
    cases = " ".join(pattern_case(k, regex) for k, regex in enumerate(patterns))
    body = f"(void)line; switch (id) {{ {cases} default: return false; }}"
    matches = f"static bool {MATCHES}(int64_t id, tt_str *s, int line) {{ {body} }}"
    return Support([*matcher(TABLES, reads_unicode(patterns)), *codes, matches])


def secret_form() -> Form:
    read = (
        f"tt_str s; if (!tt_json_read_str(node, &s, e, loc)) return false; {ctype(SECRET)} r = {{0}}; "
        "r.f_secret_value = s; *out = r; return true;"
    )
    return Form(read, 'tt_json_put_str(out, "**********", v->f_secret_value.len > 0 ? 10 : 0);')


def mailbox_form() -> Form:
    read = (
        f"tt_str n, m; if (!tt_email_read_pair(node, &n, &m, e, loc)) return false; {ctype(NAME_EMAIL)} r = {{0}}; "
        "r.f_name = n; r.f_email = m; *out = r; return true;"
    )
    return Form(read, "tt_email_write_pair(out, &v->f_name, &v->f_email);")


def url_form(name: str) -> Form:
    spec, n = c_string(rule_of(name).spec())
    read = f"tt_str spec = tt_ascii_view({spec}, {n}); return tt_url_read(node, &spec, &out->f_href, e, loc);"
    return Form(read, "tt_json_put_str(out, v->f_href.ptr, v->f_href.len);")


def forms(urls: list[str]) -> dict[str, Form]:
    return {
        EMAIL.label: Form("return tt_email_read(node, out, e, loc);"),
        NAME_EMAIL.name: mailbox_form(),
        SECRET.name: secret_form(),
        **{name: url_form(name) for name in urls},
    }


def crossing_of(prog: Program, found: Models, models: dict[str, Model], emails: bool) -> Crossing:
    urls = [name for name in prog.classes if is_url(ClassT(name))]

    def parts() -> list[str]:
        address = [header(WEBURL)] if urls or emails else []
        return [*address, *(email_definitions() if emails else []), *definitions(found.specs)]

    needed, picks = bool(urls) or emails, bool(found.specs)
    return Crossing(models, forms(urls), parts, needed, found.drops_defaults, picks, keeps_details(prog))


def keeps_details(prog: Program) -> bool:
    error = prog.classes.get("ValidationError")
    return error is not None and error.thrown and "model_details" in error.fields


LIBRARY = Library("pydantic", {**ADDRESSES, **MAILBOXES, **PATTERNS}, support=support)
