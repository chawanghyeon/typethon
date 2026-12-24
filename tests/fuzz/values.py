from collections.abc import Callable

from fuzz.core import Ctx, Parts, Scenario, lines, scenario

MODULE_TOP = """PFX_items: dict[str, Item] = {"k0": Item("a", 1), "k1": Item("b", 2)}
PFX_log: list[str] = []
PFX_counts: list[int] = [0, 0]
PFX_tags: set[str] = {"x"}


class PFX_Store:
    def __init__(self) -> None:
        self.rows: dict[str, Item] = {}

    def put(self: inout[Self], key: str, item: own[Item]) -> None:
        self.rows[key] = item

    def get(self, key: str) -> borrow[Item]:
        return self.rows[key]

    def top(self) -> borrow[Item]:
        return self.get("k0")

    def reset(self: inout[Self]) -> None:
        self.rows.clear()


PFX_store = PFX_Store()


def PFX_note(msg: str) -> None:
    global PFX_log, PFX_counts
    PFX_log.append(msg)
    PFX_counts[0] += 1


def PFX_add(key: str, name: str, n: int) -> None:
    global PFX_items, PFX_tags
    PFX_items[key] = Item(name, n)
    PFX_note("add " + key)
    PFX_tags.add(name)


def PFX_bump(key: str, k: int) -> int:
    global PFX_items, PFX_counts
    if key not in PFX_items:
        raise KeyError(key)
    item = PFX_items[key]
    item.n = (item.n + k) % 1009
    PFX_counts[1] = (PFX_counts[1] + k) % 1009
    return item.n


def PFX_remove(key: str) -> None:
    global PFX_items
    del PFX_items[key]
    PFX_note("remove " + key)


def PFX_clear() -> None:
    global PFX_items
    PFX_items.clear()


def PFX_find(key: str) -> borrow[Item]:
    global PFX_items
    return PFX_items[key]


def PFX_maybe(key: str) -> borrow[Item | None]:
    global PFX_items
    return PFX_items.get(key)


def PFX_first(rows: list[Item]) -> borrow[Item]:
    return rows[0]


def PFX_take(item: own[Item]) -> int:
    return item.n


def PFX_dump() -> list[str]:
    return [f"{k}:{v.name}:{v.n}" for k, v in PFX_items.items()]
"""
NUMBERS_TOP = """

def PFX_numbers() -> Iterator[int]:
    for it in PFX_items.values():
        yield it.n
"""
EACH_TOP = """

def PFX_each() -> Iterator[Item]:
    for it in PFX_items.values():
        yield it
"""
GROW_TOP = """

def PFX_grow(xs: list[str], w: str) -> None:
    xs.append(w)
"""
MODULE_START = ('PFX_store.put("k0", Item("s0", 0))', 'PFX_store.put("k1", Item("s1", 1))')


MODULE_SAFE = [
    lines("print(PFX_bump(KEY, NUM))"),
    lines("try:", '    print(PFX_bump("zz", NUM))', "except KeyError as $e:", '    print("missing", $e)'),
    lines('PFX_add("k2", WORD, NUM)', "print(PFX_dump())", 'PFX_remove("k2")'),
    lines("$b = PFX_find(KEY)", "$b.n = ($b.n + NUM) % 1009", "$b.name += WORD", "print($b.name, $b.n)"),
    lines('$m = PFX_maybe(<<"k0"|"zz">>)', "if $m is not None:", "    $m.n = NUM", "    print($m.name)"),
    lines("<<PFX_find(KEY).n = NUM|PFX_find(KEY).name = WORD|PFX_counts[0] += NUM|PFX_log.append(WORD)>>"),
    lines("<<PFX_tags.add(WORD)|PFX_note(WORD)|PFX_store.get(KEY).n = NUM>>"),
    lines("for $it in PFX_items.values():", "    $it.n = ($it.n + NUM) % 1009"),
    lines("$t = PFX_store.top()", "$t.n = NUM", "$t.name += WORD", "print($t.name, $t.n)"),
    lines("$rows = [ITEM, ITEM]", "$b = PFX_first($rows)", "$b.n = ($b.n + 1) % 1009", "print($rows)"),
    lines("print(PFX_take(ITEM))"),
]
STALE_PAIRS = [
    ('PFX_add(KEY, "w", 1)', "PFX_find(KEY)"),
    ("PFX_clear()", "PFX_find(KEY)"),
    ("del PFX_items[KEY]", "PFX_find(KEY)"),
    ("PFX_remove(KEY)", "PFX_items[KEY]"),
    ('PFX_items[KEY] = Item("r", 1)', "PFX_items[KEY]"),
    ("PFX_store.reset()", "PFX_store.top()"),
    ('PFX_store.put(KEY, Item("r", 1))', "PFX_store.get(KEY)"),
    ("PFX_store.rows.clear()", "PFX_store.get(KEY)"),
]
STALE = [lines(f"$b = {source}", change, "print($b.name, $b.n)") for change, source in STALE_PAIRS]
MODULE_RISKY = [
    *STALE,
    *STALE,
    lines("$m = PFX_maybe(KEY)", "PFX_clear()", "if $m is not None:", "    print($m.n)"),
    lines("for $it in PFX_items.values():", '    PFX_add("k5", WORD, NUM)', "    print($it.n)"),
    lines("for $it in PFX_each():", "    PFX_remove(KEY)", "    print($it.name)", need=(EACH_TOP,)),
    lines("for $n in PFX_numbers():", "    PFX_clear()", "    print($n)", need=(NUMBERS_TOP,)),
    lines('PFX_note("seed")', "for $line in PFX_log:", "    PFX_note($line)"),
    lines("$keep: list[Item] = []", "$keep.append(PFX_find(KEY))", "print($keep)"),
    lines("print(PFX_take(PFX_find(KEY)))"),
    lines("$b = PFX_first([ITEM])", "print($b.n)"),
    lines("$rows = [ITEM]", "$b = PFX_first($rows)", "<<$rows.append(ITEM)|$rows.clear()|$rows = []>>", "print($b.n)"),
    lines("$b = PFX_find(KEY)", "$z = $b", "PFX_clear()", "print($z.n)"),
    lines("PFX_grow(PFX_log, WORD)", need=(GROW_TOP,)),
]
MODULE_TAIL = lines("print(PFX_dump(), PFX_log, PFX_counts, sorted(PFX_tags), PFX_store.top())")


def module_values(c: Ctx) -> Scenario:
    return scenario(c, Parts(MODULE_TOP, MODULE_SAFE, MODULE_RISKY, MODULE_TAIL, MODULE_START))


MODES_TOP = """class PFX_Bag:
    def __init__(self, items: own[list[int]]) -> None:
        self.items: list[int] = items

    def add(self: inout[Self], v: int) -> None:
        self.items.append(v)

    def total(self) -> int:
        t = 0
        for x in self.items:
            t = (t + x) % 100003
        return t


def PFX_grow(xs: inout[list[int]], v: int) -> None:
    xs.append(v)


def PFX_rename(it: inout[Item], name: str) -> None:
    it.name = name


def PFX_bump(it: inout[Item], k: int) -> int:
    it.n = (it.n + k) % 1009
    return it.n


def PFX_keep(xs: own[list[int]]) -> PFX_Bag:
    return PFX_Bag(xs)


def PFX_swap(a: inout[list[int]], b: inout[list[int]]) -> None:
    a.append(len(b))
    b.append(len(a))


def PFX_shout(text: str) -> str:
    text = text.strip()
    text += "!"
    return text.upper()


def PFX_pair(a: inout[Item], b: inout[Item]) -> None:
    a.n = b.n
    b.n += 1


def PFX_push(rows: inout[list[Item]], item: own[Item]) -> None:
    rows.append(item)
"""
MODES_SAFE = [
    lines("$v = INTS", "PFX_grow($v, NUM)", "PFX_grow($v, NUM)", "print($v)"),
    lines("$it = ITEM", "PFX_rename($it, WORD)", "print(PFX_bump($it, NUM), $it)"),
    lines("$xs = INTS", "$bag = PFX_keep($xs)", "$bag.add(NUM)", "print($bag.items, $bag.total())"),
    lines("$a = INTS", "$b = INTS", "PFX_swap($a, $b)", "print($a, $b)"),
    lines("$s = WORD", "print(PFX_shout($s), [$s])", "PFX_grow([1], NUM)"),
    lines("$x = ITEM", "$y = ITEM", "PFX_pair($x, $y)", "print($x, $y)"),
]
MODES_RISKY = [
    lines("$xs = INTS", "$bag = PFX_keep($xs)", "print($xs, $bag.items)"),
    lines("$xs = INTS", "$bag = PFX_keep($xs)", "PFX_grow($xs, 1)", "print($bag.items)"),
    lines("$v = INTS", "PFX_swap($v, $v)", "$x = ITEM", "PFX_pair($x, $x)", "print($v, $x)"),
    lines("$v = INTS", "for $e in $v:", "    PFX_grow($v, $e)"),
    lines("$rows = [ITEM]", "$b = $rows[0]", "PFX_push($rows, ITEM)", "print($b.n)"),
    lines("$bag = PFX_Bag(INTS)", "for $x in $bag.items:", "    $bag.add($x)"),
    lines("$bag = PFX_Bag(INTS)", "$b = $bag.items", "$bag.add(1)", "print($b)"),
]
MODES_TAIL = lines("print(PFX_shout(WORD))")


def written_contracts(c: Ctx) -> Scenario:
    return scenario(c, Parts(MODES_TOP, MODES_SAFE, MODES_RISKY, MODES_TAIL))


CONDITIONAL_TOP = """def PFX_pick(a: list[Item], b: list[Item], left: bool) -> borrow[Item]:
    return a[0] if left else b[0]
"""
ROWS = ("$a = [ITEM, ITEM]", "$b = [ITEM]")
ROW_CHANGE = "<<$a.append(ITEM)|$b.clear()|$a.pop()|$b.insert(0, ITEM)|$a = [ITEM]>>"
CONDITIONAL_SAFE = [
    lines(
        *ROWS, "$x = $a[0] if len($a) > NUM else $b[0]", "$x.n = ($x.n + 1) % 1009", "print($x.name)", "print($a, $b)"
    ),
    lines(*ROWS, "$x = $b[0] if len($a) > NUM else $a[0]", "print($x)", "$a.append(ITEM)", "print($a)"),
    lines(*ROWS, "$x = PFX_pick($a, $b, <<True|False>>)", "$x.name += WORD", "print($x.name)", "print($b)"),
    lines(*ROWS, "$x = $a[0] if $a else None", "if $x is not None:", "    $x.n += 1", "    print($x.name)"),
    lines(
        "$a = [WORD, WORD]",
        "$b = [WORD]",
        "$s = $a[0] if len($a) > 1 else $b[0]",
        "print($s)",
        "$a.append(WORD)",
        "print($a)",
    ),
    lines(
        '$d = {"k": ITEM}',
        '$e = {"k": ITEM}',
        '$x = $d["k"] if len($d) > 1 else $e["k"]',
        "$x.n += 5",
        "print($x.n)",
        "print($d, $e)",
    ),
]
CONDITIONAL_RISKY = [
    lines(*ROWS, "$x = $a[0] if NUM > 3 else $b[0]", ROW_CHANGE, "print($x.n)"),
    lines(*ROWS, "$x = PFX_pick($a, $b, <<True|False>>)", ROW_CHANGE, "print($x.name)"),
]
CONDITIONAL_TAIL = lines("print(NUM)")


def conditional_borrows(c: Ctx) -> Scenario:
    return scenario(c, Parts(CONDITIONAL_TOP, CONDITIONAL_SAFE, CONDITIONAL_RISKY, CONDITIONAL_TAIL))


VALUES: list[Callable[[Ctx], Scenario]] = [module_values, written_contracts, conditional_borrows]
