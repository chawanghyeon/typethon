import ast

from typethon.astutil import calls_hidden
from typethon.context import CheckContext
from typethon.errors import Code, InternalError, error_at
from typethon.hashing import NATIVES as DIGESTS
from typethon.natives import PREFIX, lookup
from typethon.program import CallTarget, Extern
from typethon.re_prelude import NATIVES as MATCHING
from typethon.sqlite_prelude import NATIVES as DATABASE
from typethon.types import Mode, ParamT, Type, show
from typethon.url_prelude import NATIVES as ADDRESSES

NATIVES = {**DIGESTS, **MATCHING, **ADDRESSES, **DATABASE}


class NativeCalls(CheckContext):
    calls: dict[ast.Call, CallTarget]

    def is_native_call(self, e: ast.Call) -> bool:
        return calls_hidden(e, PREFIX)

    def native_call(self, e: ast.Call) -> Type:
        assert isinstance(e.func, ast.Name)
        name = e.func.id.removeprefix(PREFIX)
        overloads = NATIVES.get(name)
        if overloads is None:
            raise InternalError(f"the compiler wrote a call of `{name}`, which no native function stands for")
        types = self.args(e, [(None, Mode.READ)] * len(overloads[0].params), name)
        if any(isinstance(t, ParamT) for t in types):
            return overloads[0].result
        found = lookup(NATIVES, name, types)
        if found is None:
            shown = ", ".join(show(t) for t in types)
            raise error_at(
                e, Code.INVALID_ARGUMENT_TYPE, f"this function of the standard library does not take ({shown})"
            )
        self.calls[e] = Extern(found.c)
        return found.result
