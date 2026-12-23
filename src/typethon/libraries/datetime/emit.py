from typethon.codegen.c_types import ctype, mangle
from typethon.libraries.datetime.type import TIMEDELTA, TZINFO
from typethon.middle.library import CText, Derived, DerivedCall
from typethon.middle.types import STR, OptT, Type


def c_name(op: str) -> str:
    return f"tt_dt_{op.replace('.', '_').replace('$', '')}"


def optional(t: Type) -> tuple[str, str]:
    return ctype(OptT(t)), f"tt_some_{mangle(OptT(t))}"


def zone_definition(name: str) -> str:
    zone, some = optional(TZINFO)
    return (
        f"static {zone} tt_dt_{name}_tzinfo(tt_N_{name} a, int line) {{\n"
        f"    int64_t kind = tt_dt_{name}_tzkind(a, line);\n"
        f"    if (!kind) return ({zone}){{0}};\n"
        f"    return {some}((tt_N_tzinfo){{kind, tt_dt_{name}_tzvalue(a, line)}});\n}}"
    )


def offset_definition() -> str:
    delta, some = optional(TIMEDELTA)
    return (
        f"static {delta} tt_dt_datetime_utcoffset(tt_N_datetime a, int line) {{\n"
        f"    return a.f8 ? {some}(tt_dt_td_wide(a.f9, line)) : ({delta}){{0}};\n}}"
    )


def saving_definition() -> str:
    delta, some = optional(TIMEDELTA)
    return (
        f"static {delta} tt_dt_datetime_dst(tt_N_datetime a, int line) {{\n"
        f"    if (!a.f10 || tt_zi_local(tt_zi_zone(a.f10))) return ({delta}){{0}};\n"
        f"    return {some}(tt_dt_td_wide(tt_dt_tti(&a, a.f7)->dstoff * TT_DT_US_SEC, line));\n}}"
    )


def name_definition() -> str:
    text, some = optional(STR)
    return (
        f"static {text} tt_dt_datetime_tzname(tt_N_datetime a, int line) {{\n"
        "    char b[64];\n"
        "    const char *name = a.f10 ? tt_dt_tti(&a, a.f7)->abbr : b;\n"
        f"    if (!a.f8) return ({text}){{0}};\n"
        "    if (!a.f10) tt_dt_text_timezone(b, sizeof b, (tt_N_timezone){a.f9});\n"
        f"    return {some}(tt_str_new(name, (int64_t)strlen(name)));\n}}"
    )


DEFINED = {
    "datetime.$tzinfo": zone_definition("datetime"),
    "time.$tzinfo": zone_definition("time"),
    "datetime.utcoffset": offset_definition(),
    "datetime.dst": saving_definition(),
    "datetime.tzname": name_definition(),
}


def defined(op: str) -> Derived:
    def emit(call: DerivedCall) -> CText:
        return CText(f"{c_name(op)}({call.args[0]}, {call.line})", helpers=(DEFINED[op],))

    return Derived(emit)
