import ast

from typethon.libraries.auth.jwt_prelude import CLAIM
from typethon.libraries.dataclasses.values import as_dict
from typethon.middle.library import CText, Derived, DerivedCall, Site
from typethon.middle.types import JSONV, Mode, Prim, Type, present

GIVEN, DATED = "jwt_given", "jwt_dated"


def claim(site: Site, e: ast.Call, expected: Type | None) -> Type:
    [value] = e.args
    kept = expected is None or present(expected) == JSONV
    if kept and present(site.expr(site.read_twice(value), None, Mode.READ)) == Prim("datetime"):
        site.args(e, [(None, Mode.READ)], CLAIM)
        site.derive(e, DATED)
        return JSONV
    site.derive(e, GIVEN)
    return site.expr(value, expected, Mode.OWN)


def given(call: DerivedCall) -> CText:
    return CText(call.args[0])


DERIVED = {GIVEN: Derived(given), DATED: Derived(as_dict, runs=True)}
