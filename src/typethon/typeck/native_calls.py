import ast

from typethon.diagnostics.errors import Code, InternalError, error_at
from typethon.lowering.builtin_lowering import NATIVES as CORE
from typethon.middle.natives import PREFIX, lookup
from typethon.middle.program import CallTarget, Extern
from typethon.middle.types import NONE, SYNC_HANDLE, ListT, Mode, ParamT, Type, show
from typethon.models.email_prelude import NATIVES as MAILBOXES
from typethon.models.source import NATIVES as PATTERNS
from typethon.models.url_prelude import NATIVES as ADDRESSES
from typethon.stdlib.asyncio.prelude import NATIVES as WAITING
from typethon.stdlib.asyncio.prelude import POP, PUSH
from typethon.stdlib.asyncio.process_prelude import NATIVES as RUNNING
from typethon.stdlib.asyncio.stream_prelude import NATIVES as STREAMING
from typethon.stdlib.auth.hashing import NATIVES as DIGESTS
from typethon.stdlib.auth.jwt_prelude import NATIVES as TOKENS
from typethon.stdlib.auth.password_prelude import NATIVES as PASSWORDS
from typethon.stdlib.http.prelude import NATIVES as NETWORK
from typethon.stdlib.re.prelude import NATIVES as MATCHING
from typethon.stdlib.signals import NATIVES as SIGNALLING
from typethon.stdlib.sql.sqlite_prelude import NATIVES as DATABASE
from typethon.syntax.astutil import calls_hidden
from typethon.typeck.context import CheckContext

NATIVES = {
    **DIGESTS,
    **MATCHING,
    **ADDRESSES,
    **DATABASE,
    **WAITING,
    **STREAMING,
    **RUNNING,
    **SIGNALLING,
    **TOKENS,
    **PASSWORDS,
    **CORE,
    **NETWORK,
    **MAILBOXES,
    **PATTERNS,
}
QUEUED = {PUSH: (Mode.OWN, "tt_sync_push"), POP: (Mode.READ, "tt_sync_pop")}


class NativeCalls(CheckContext):
    calls: dict[ast.Call, CallTarget]

    def is_native_call(self, e: ast.Call) -> bool:
        return calls_hidden(e, PREFIX)

    def native_call(self, e: ast.Call) -> Type:
        assert isinstance(e.func, ast.Name)
        name = e.func.id.removeprefix(PREFIX)
        if name in QUEUED:
            return self.queued_call(e, name)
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
        return self.extern(e, found)

    def queued_call(self, e: ast.Call, name: str) -> Type:
        mode, c = QUEUED[name]
        handle, item = self.args(e, [(None, Mode.READ), (None, mode)], name)
        if handle != SYNC_HANDLE or (name == POP and not isinstance(item, ListT)):
            raise InternalError(f"the compiler wrote a call of `{name}` with {show(handle)} and {show(item)}")
        if item == NONE:
            raise error_at(e, Code.INVALID_ARGUMENT_TYPE, "an `asyncio.Queue` holds items of a type other than None")
        self.calls[e] = Extern(c)
        return item.elem if isinstance(item, ListT) and name == POP else NONE
