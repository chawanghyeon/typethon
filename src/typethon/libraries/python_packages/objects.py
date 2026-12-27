from typethon.middle.types import BOOL, FLOAT, INT, STR, CoroT, OpaqueRules, OpaqueT, Step

HEADER = "core/packages.h"
AWAITED = "aio/awaited.h"
NAME = "package"
CONVERTED: dict[str, Step] = {
    "int": (INT, "tt_package_int({0})"),
    "float": (FLOAT, "tt_package_float({0})"),
    "bool": (BOOL, "tt_package_bool({0})"),
    "str": (STR, "tt_package_text({0}, PyObject_Str)"),
    "repr": (STR, "tt_package_text({0}, PyObject_Repr)"),
}


def converted(name: str, others: object) -> Step | None:
    return None if others else CONVERTED.get(name)


OBJECT = OpaqueT(
    "object of a Python package", OpaqueRules(c=NAME, open=NAME, conversion=converted, formatter="__format__")
)
FUTURE = CoroT("$future_package", OBJECT, native="Apackage", framed=True)
