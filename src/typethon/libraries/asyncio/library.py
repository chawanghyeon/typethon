from typethon.libraries.asyncio import queue
from typethon.middle.library import Derived, Library
from typethon.stdlib.asyncio.prelude import NATIVES as WAITING
from typethon.stdlib.asyncio.prelude import POP, PUSH
from typethon.stdlib.asyncio.process_prelude import NATIVES as RUNNING
from typethon.stdlib.asyncio.stream_prelude import NATIVES as STREAMING

ASYNCIO = Library(
    name="asyncio",
    natives={**WAITING, **STREAMING, **RUNNING},
    derived={PUSH: Derived(queue.push, queue.check_push), POP: Derived(queue.pop, queue.check_pop)},
)
