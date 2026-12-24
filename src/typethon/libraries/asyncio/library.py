from typethon.libraries.asyncio import queue
from typethon.libraries.asyncio.calls import CALLS, REFUSED, STARTS
from typethon.libraries.asyncio.prelude import HANDLES, POP, PREFIX, PUSH, SYNC_HANDLE, SYNC_NODE
from typethon.libraries.asyncio.prelude import NATIVES as WAITING
from typethon.libraries.asyncio.process_prelude import LISTENING, SPAWNING
from typethon.libraries.asyncio.shared_locals import share_locals
from typethon.libraries.asyncio.stream_prelude import NATIVES as STREAMING
from typethon.libraries.asyncio.sync import BUILTIN_ERRORS, RENAMED, BuiltinErrors, collect_sync
from typethon.libraries.asyncio.sync import CALLS as WRITTEN
from typethon.libraries.filesystem.library import FILES, PROCESS
from typethon.middle.library import Derived, Library, NeededHeader, Phase, Stage
from typethon.middle.natives import native_table
from typethon.middle.types import ClassRules, TaskT

NEEDS = (
    NeededHeader("aio/sync.h", classes=(PREFIX,)),
    NeededHeader("aio/streams.h", ("tt_wire_", "tt_server_", "tt_child_")),
    NeededHeader("aio/listen.h", ("tt_server_",)),
    NeededHeader("aio/signals.h", ("tt_heard_",)),
    NeededHeader("aio/children.h", ("tt_child_",)),
)

ASYNCIO = Library(
    name="asyncio",
    module=True,
    functions=CALLS,
    refused=REFUSED,
    rewritten={"asyncio": (*RENAMED, *WRITTEN, *BUILTIN_ERRORS)},
    task_starts=STARTS,
    natives={
        **WAITING,
        **STREAMING,
        **native_table(LISTENING),
        **native_table(SPAWNING, (FILES, PROCESS)),
    },
    derived={PUSH: Derived(queue.push, queue.check_push), POP: Derived(queue.pop, queue.check_pop)},
    class_rules=dict.fromkeys(HANDLES, ClassRules(handle=True)),
    hidden={"$sync_handle": SYNC_HANDLE, "$sync_node": SYNC_NODE},
    needs=NEEDS,
    generics={"asyncio.Task": TaskT},
    runner="asyncio.run",
    stages=(
        Stage(Phase.ENUMS, lambda tree, given: collect_sync(tree, given.errors)),
        Stage(Phase.PROGRAMS, lambda tree, given: BuiltinErrors().visit(tree)),
        Stage(Phase.TYPED_DICTS, lambda tree, given: share_locals(tree, given.errors, given.libraries)),
    ),
)
