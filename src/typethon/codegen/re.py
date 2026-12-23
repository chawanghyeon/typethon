from typethon.codegen.headers import RE_MODULE, REGEX, header
from typethon.codegen.intrinsics import c_string
from typethon.codegen.regex import code_table, unicode_definition
from typethon.middle.program import Program
from typethon.middle.regex_compile import Regex

TABLES = "tt_rx_unicode_tables"


def names_table(k: int, regex: Regex) -> str:
    items = ", ".join(c_string(name)[0] for name in regex.names)
    return f"static const char *const tt_rx_names_{k}[] = {{{items}}};"


def program_entry(k: int, regex: Regex) -> str:
    pattern, size = c_string(regex.pattern)
    more = TABLES if regex.unicode else "NULL"
    fields = [f"tt_rx_code_{k}", more, pattern, str(size), str(regex.groups), str(regex.flags), f"tt_rx_names_{k}"]
    return f"{{{', '.join(fields)}}}"


def regex_functions(prog: Program) -> list[str]:
    if prog.regexes is None:
        return []
    found = prog.regexes
    out = [header(REGEX)]
    if any(r.unicode for r in found):
        out.append(unicode_definition(TABLES))
    for k, regex in enumerate(found):
        out += [code_table(regex, f"tt_rx_code_{k}"), names_table(k, regex)]
    entries = [program_entry(k, regex) for k, regex in enumerate(found)] or ["{0}"]
    out.append(f"static const tt_rx_prog tt_rx_progs[] = {{{', '.join(entries)}}};")
    out.append(header(RE_MODULE))
    return out
