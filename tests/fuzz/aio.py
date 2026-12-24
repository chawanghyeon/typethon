from collections.abc import Callable

from fuzz.core import Ctx, Parts, Scenario, lines, scenario

ASYNC_TOP = """PFX_items: dict[str, Item] = {"k0": Item("a", 1), "k1": Item("b", 2)}
PFX_log: list[str] = []


async def PFX_step(name: str, rounds: int) -> int:
    global PFX_log
    for i in range(rounds):
        PFX_log.append(name + str(i))
        await asyncio.sleep(0)
    return rounds


async def PFX_bump(key: str, k: int) -> int:
    global PFX_items
    item = PFX_items[key]
    item.n = (item.n + k) % 1009
    await asyncio.sleep(0)
    return PFX_items[key].n


async def PFX_read(key: str) -> str:
    await asyncio.sleep(0)
    return PFX_items[key].name


async def PFX_total(xs: own[list[int]]) -> int:
    t = 0
    for x in xs:
        t += x
        await asyncio.sleep(0)
    return t


async def PFX_risky(n: int) -> int:
    await asyncio.sleep(0)
    if n > 2:
        raise ValueError(f"big {n}")
    return n
"""
WIPE_TOP = """

async def PFX_wipe() -> None:
    global PFX_items
    await asyncio.sleep(0)
    PFX_items.clear()
"""
FIND_TOP = """

def PFX_find(key: str) -> Item:
    return PFX_items[key]
"""
EACH_TOP = """

def PFX_each() -> Iterator[Item]:
    for it in PFX_items.values():
        yield it
"""
SUM_TOP = """

async def PFX_sum(xs: list[int]) -> int:
    await asyncio.sleep(0)
    return sum(xs)
"""
LABEL_TOP = """

async def PFX_label(item: Item) -> str:
    await asyncio.sleep(0)
    return item.name
"""


ASYNC_SAFE = [
    lines(
        "$t1 = asyncio.create_task(PFX_step(WORD, <<0|1|2|3>>))",
        "$t2 = asyncio.create_task(PFX_bump(KEY, NUM))",
        "await asyncio.sleep(0)",
        "print(await $t1, await $t2, PFX_log)",
    ),
    lines(
        "$r = await asyncio.gather(PFX_step(WORD, <<0|1|2|3>>), PFX_step(WORD, <<0|1|2|3>>))",
        "print($r, PFX_log)",
    ),
    lines("$x, $y = await asyncio.gather(PFX_bump(KEY, NUM), PFX_read(KEY))", "print($x, $y)"),
    lines("print(await PFX_bump(KEY, NUM), PFX_items[KEY].name)"),
    lines("$xs = INTS", "$t = asyncio.create_task(PFX_total($xs))", "print(await $t, await PFX_total(INTS))"),
    lines("try:", "    print(await PFX_risky(NUM))", "except ValueError as $e:", '    print("caught", $e)'),
    lines(
        "try:",
        "    print(await asyncio.gather(PFX_risky(1), PFX_risky(NUM)))",
        "except ValueError as $e:",
        '    print("caught", $e)',
    ),
    lines(
        "$t = asyncio.create_task(PFX_step(WORD, 3))",
        "await asyncio.sleep(0)",
        "print($t.cancel())",
        "try:",
        "    await $t",
        "except asyncio.CancelledError:",
        '    print("cancelled")',
    ),
    lines("$v = PFX_items[KEY].n", "await asyncio.sleep(0)", "print($v, await PFX_read(KEY))"),
    lines("print(await asyncio.wait_for(PFX_bump(KEY, NUM), 1))"),
]
ASYNC_RISKY = [
    lines(
        "$t = asyncio.create_task(PFX_wipe())",
        "$b = PFX_items[KEY]",
        "await asyncio.sleep(0)",
        "print($b.name)",
        "await $t",
        need=(WIPE_TOP,),
    ),
    lines("$b = PFX_items[KEY]", "print(await PFX_bump(KEY, NUM), $b.n)"),
    lines("$b = PFX_find(KEY)", "await PFX_bump(KEY, 1)", "print($b.n)", need=(FIND_TOP,)),
    lines(
        "$b = PFX_find(KEY)",
        "await asyncio.gather(PFX_wipe(), PFX_step(WORD, 1))",
        "print($b.n)",
        need=(FIND_TOP, WIPE_TOP),
    ),
    lines(
        "$t = asyncio.create_task(PFX_wipe())",
        "for $it in PFX_items.values():",
        "    await asyncio.sleep(0)",
        "    print($it.name)",
        "await $t",
        need=(WIPE_TOP,),
    ),
    lines("for $it in PFX_each():", "    print(await PFX_bump(KEY, 1), $it.name)", need=(EACH_TOP,)),
    lines(
        "$xs = INTS",
        "$t = asyncio.create_task(PFX_sum($xs))",
        "$xs.append(1)",
        "print(await $t)",
        need=(SUM_TOP,),
    ),
    lines("$xs = INTS", "print(await asyncio.gather(PFX_total($xs), PFX_total($xs)))"),
    lines(
        "$b = PFX_find(KEY)",
        "$t = asyncio.create_task(PFX_label($b))",
        "print(await $t)",
        need=(FIND_TOP, LABEL_TOP),
    ),
    lines("$k = PFX_step(WORD, 1)", "print(await $k)"),
]
ASYNC_TAIL = lines("print(PFX_log, PFX_items)")


def tasks_scenario(c: Ctx) -> Scenario:
    return scenario(c, Parts(ASYNC_TOP, ASYNC_SAFE, ASYNC_RISKY, ASYNC_TAIL), is_async=True)


ASYNC: list[Callable[[Ctx], Scenario]] = [tasks_scenario]
