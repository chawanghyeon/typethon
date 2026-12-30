from typethon.libraries.asyncio import groups, queue
from typethon.libraries.asyncio.calls import CALLS, REFUSED, STARTS
from typethon.libraries.asyncio.prelude import (
    GROUPS,
    HANDLES,
    POP,
    PREFIX,
    PUSH,
    SYNC,
    SYNC_HANDLE,
    SYNC_NODE,
    WAITED_ON,
)
from typethon.libraries.asyncio.prelude import NATIVES as WAITING
from typethon.libraries.asyncio.process_prelude import LISTENING, SPAWNING
from typethon.libraries.asyncio.stream_prelude import LISTEN, STREAMS_HEADER
from typethon.libraries.asyncio.stream_prelude import NATIVES as STREAMING
from typethon.libraries.asyncio.sync import BUILTIN_ERRORS, RENAMED, BuiltinErrors, collect_sync
from typethon.libraries.asyncio.sync import CALLS as WRITTEN
from typethon.libraries.filesystem.library import PROCESS, SOCKETS
from typethon.middle.library import Derived, Errors, Header, Library, Phase, Stage
from typethon.middle.natives import native_table
from typethon.middle.types import COPY_PARTS, COPY_RAISES, ClassRules, TaskT

SIGNALS, CHILDREN = "aio/signals.h", "aio/children.h"
HEADERS = (
    Header(SYNC, on_loop=True),
    Header(GROUPS, needs=(SYNC,), on_loop=True),
    Header(STREAMS_HEADER, needs=(SYNC, SOCKETS), on_loop=True),
    Header(LISTEN, needs=(STREAMS_HEADER,), on_loop=True),
    Header(SIGNALS, needs=(SYNC,), on_loop=True),
    Header(CHILDREN, needs=(PROCESS, STREAMS_HEADER), on_loop=True),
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
        **native_table(LISTENING, (SIGNALS,)),
        **native_table(SPAWNING, (CHILDREN,)),
    },
    derived={
        PUSH: Derived(queue.push, queue.check_push),
        POP: Derived(queue.pop, queue.check_pop),
        groups.HOLD: Derived(groups.hold, groups.check_hold),
    },
    methods={"AsyncioTaskGroup.create_task": groups.create_task},
    class_rules={
        **dict.fromkeys(HANDLES, ClassRules(handle=True, uncopied=COPY_RAISES)),
        **dict.fromkeys(WAITED_ON, ClassRules(handle=True, uncopied=COPY_PARTS)),
        f"{PREFIX}TaskGroup": ClassRules(handle=True, uncopied=COPY_RAISES, keeps_tasks=True),
    },
    hidden={"$sync_handle": SYNC_HANDLE, "$sync_node": SYNC_NODE},
    type_headers={SYNC_HANDLE: (SYNC,), SYNC_NODE: (SYNC,)},
    headers=HEADERS,
    errors=Errors({}, homes={"CancelledError": "asyncio"}),
    generics={"asyncio.Task": TaskT},
    steady=("returncode",),
    runner="asyncio.run",
    stages=(
        Stage(Phase.ENUMS, lambda tree, given: collect_sync(tree, given.errors, given.executable)),
        Stage(Phase.PROGRAMS, lambda tree, given: BuiltinErrors().visit(tree)),
    ),
    writes=("Asyncio*",),
)
