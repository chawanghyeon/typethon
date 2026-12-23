from typethon.libraries.asyncio import queue
from typethon.libraries.asyncio.calls import CALLS, REFUSED, STARTS
from typethon.libraries.asyncio.prelude import NATIVES as WAITING
from typethon.libraries.asyncio.prelude import POP, PUSH
from typethon.libraries.asyncio.process_prelude import LISTENING, SPAWNING
from typethon.libraries.asyncio.stream_prelude import NATIVES as STREAMING
from typethon.libraries.filesystem.library import FILES, PROCESS
from typethon.middle.library import Derived, Library
from typethon.middle.natives import native_table

ASYNCIO = Library(
    name="asyncio",
    module=True,
    functions=CALLS,
    refused=REFUSED,
    task_starts=STARTS,
    natives={
        **WAITING,
        **STREAMING,
        **native_table(LISTENING),
        **native_table(SPAWNING, (FILES, PROCESS)),
    },
    derived={PUSH: Derived(queue.push, queue.check_push), POP: Derived(queue.pop, queue.check_pop)},
)
