from typethon.libraries.sqlite3 import calls, rows
from typethon.libraries.sqlite3.prelude import NATIVES
from typethon.middle.library import Derived, Library

SQLITE3 = Library(
    name="sqlite3",
    natives=NATIVES,
    derived={
        calls.PACK: Derived(rows.pack, calls.packing(calls.PACK)),
        calls.PACKS: Derived(rows.packs, calls.packing(calls.PACKS)),
        calls.ONE: Derived(rows.one),
        calls.ALL: Derived(rows.many),
        calls.MANY: Derived(rows.many),
    },
    methods=calls.ROWS,
    prepare={method: calls.prepared(name) for method, name in calls.PREPARED.items()},
    runtime=rows.runtime,
)
