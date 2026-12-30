from dataclasses import dataclass

from typethon.codegen.c_names import ctype
from typethon.codegen.intrinsics import c_string
from typethon.libraries.json.crossing import FAILURE, FAILURE_DETAILS, Crossing, Form, Model
from typethon.libraries.pydantic.dump_specs import definitions
from typethon.libraries.pydantic.email_tables import EMAIL, EMAIL_CHECK, EMAIL_TEXT, NAME_EMAIL
from typethon.libraries.pydantic.rewrite import Models
from typethon.libraries.pydantic.url_types import WEB_URL, is_url, rule_of
from typethon.libraries.re.regex_compile import Regex
from typethon.middle.library import Header, Part
from typethon.middle.program import Program
from typethon.middle.types import ClassT

SECRET = ClassT("SecretStr")


@dataclass(frozen=True)
class Patterns:
    regexes: list[Regex]


def secret_form() -> Form:
    read = (
        "tt_str s; if (!tt_json_read_str(node, &s, e, loc)) return false; "
        'if (s.len == 10 && memcmp(s.ptr, "**********", 10) == 0 && tt_fail_lost(e, "a `SecretStr`")) '
        f"{{ tt_drop_str(&s); return false; }} {ctype(SECRET)} r = {{0}}; "
        "r.f_$secret_value = s; *out = r; return true;"
    )
    write = 'tt_json_put_str(out, "**********", v->f_$secret_value.len > 0 ? 10 : 0);'
    made = "function-after[SecretStr(), str]"
    either = f"json-or-python[json={made},python=union[is-instance[SecretStr],{made}]]"
    return Form(read, write, "v->f_$secret_value.chars", f"lax-or-strict[lax={either},strict={either}]")


def mailbox_form() -> Form:
    read = (
        f"tt_str n, m; if (!tt_email_read_pair(node, &n, &m, e, loc)) return false; {ctype(NAME_EMAIL)} r = {{0}}; "
        "r.f_name = n; r.f_email = m; *out = r; return true;"
    )
    label = "function-after[_validate(), json-or-python[json=str,python=union[is-instance[NameEmail],str]]]"
    return Form(read, "tt_email_write_pair(out, &v->f_name, &v->f_email);", label=label)


def url_form(name: str) -> Form:
    spec, n = c_string(rule_of(name).spec())
    read = f"tt_str spec = tt_ascii_view({spec}, {n}); return tt_url_read(node, &spec, &out->f_$href, e, loc);"
    write = "tt_json_put_str(out, v->f_$href.ptr, v->f_$href.len);"
    return Form(read, write, label="function-wrap[wrap_val()]")


def forms(urls: list[str]) -> dict[str, Form]:
    return {
        EMAIL.label: Form("return tt_email_read(node, out, e, loc);", label="function-after[_validate(), str]"),
        NAME_EMAIL.name: mailbox_form(),
        SECRET.name: secret_form(),
        **{name: url_form(name) for name in urls},
    }


def crossing_of(prog: Program, found: Models, models: dict[str, Model], emails: bool) -> Crossing:
    urls = [name for name in prog.classes if is_url(ClassT(name))]

    def parts() -> list[Part]:
        address = [Header(WEB_URL)] if urls or emails else []
        return [*address, *(map(Header, (EMAIL_TEXT, EMAIL_CHECK)) if emails else ()), *definitions(found.specs)]

    detailed, picks = keeps_details(prog), bool(found.specs)
    needed = bool(urls) or emails or detailed
    return Crossing(models, forms(urls), parts, needed, found.drops_defaults, picks, detailed)


def keeps_details(prog: Program) -> bool:
    error = prog.classes.get(FAILURE)
    return error is not None and error.thrown and FAILURE_DETAILS in error.fields
