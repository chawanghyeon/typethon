from collections.abc import Callable

from fuzz.core import Ctx, Parts, Scenario, lines, scenario

TABLE_TOP = """class PFX_Table:
    def __init__(self) -> None:
        self.keys: list[str] = []
        self.values: list[int] = []

    def __len__(self) -> int:
        return len(self.keys)

    def __contains__(self, key: str) -> bool:
        return key in self.keys

    def __getitem__(self, key: str) -> int:
        return self.values[self.keys.index(key)]

    def __setitem__(self: inout[PFX_Table], key: str, value: int) -> None:
        if key in self.keys:
            self.values[self.keys.index(key)] = value
            return
        self.keys.append(key)
        self.values.append(value)

    def __delitem__(self: inout[PFX_Table], key: str) -> None:
        i = self.keys.index(key)
        del self.keys[i]
        del self.values[i]


class PFX_Owner:
    def __init__(self) -> None:
        self.table: PFX_Table = PFX_Table()


PFX_table = PFX_Table()


def PFX_put(key: str, value: int) -> None:
    global PFX_table
    PFX_table[key] = value


def PFX_get(key: str) -> int:
    return PFX_table[key] if key in PFX_table else -1
"""
REG_TOP = """

class PFX_Reg:
    def __init__(self) -> None:
        self.rows: list[Item] = [Item("r0", 0), Item("r1", 1)]

    def __getitem__(self, index: int) -> borrow[Item]:
        return self.rows[index]

    def __setitem__(self: inout[PFX_Reg], index: int, item: own[Item]) -> None:
        self.rows[index] = item

    def __delitem__(self: inout[PFX_Reg], index: int) -> None:
        del self.rows[index]
"""
TABLE_SAFE = [
    lines(
        "$t = PFX_Table()",
        '$t["a"] = NUM',
        '$t["b"] = $t["a"] + NUM',
        'print($t["a"], $t["b"], len($t))',
        'if "a" in $t:',
        '    del $t["a"]',
        "print(len($t), $t.keys)",
    ),
    lines(
        "$o = PFX_Owner()",
        '$o.table["x"] = NUM',
        '$o.table["y"] = $o.table["x"] * 2',
        'del $o.table["x"]',
        'print($o.table.keys, $o.table["y"])',
    ),
    lines('$k = <<"m"|"n">>', "PFX_put($k, NUM)", "print(PFX_get($k))"),
    lines('$k = <<"m"|"n">>', "PFX_table[$k] = NUM", "print(PFX_get($k))"),
    lines('$k = <<"m"|"n">>', "if $k in PFX_table:", "    del PFX_table[$k]"),
]
TABLE_RISKY = [
    lines("$t = PFX_Table()", '$t["a"] = 1', '$t["b"] = 2', "for $k in $t.keys:", "    del $t[$k]"),
    lines("$t = PFX_Table()", '$t["a"] = 1', "$b = $t.keys", '$t["z"] = NUM', "print($b)"),
    lines('PFX_put("m", 1)', "for $k in PFX_table.keys:", '    PFX_put("q" + $k, 1)'),
    lines(
        "$reg = PFX_Reg()", "$b = $reg[0]", "<<$reg[0] = ITEM|del $reg[0]|del $reg[1]>>", "print($b.n)", need=(REG_TOP,)
    ),
    lines("$reg = PFX_Reg()", "$b = $reg[1]", "$b.n = NUM", "print($b.name, $reg[1].n)", need=(REG_TOP,)),
]
TABLE_TAIL = lines("print(PFX_table.keys, PFX_table.values, len(PFX_table))")


def tables(c: Ctx) -> Scenario:
    return scenario(c, Parts(TABLE_TOP, TABLE_SAFE, TABLE_RISKY, TABLE_TAIL))


STACK_TOP = """class PFX_Stack(Generic[T]):
    def __init__(self) -> None:
        self.items: list[T] = []

    def push(self: inout[Self], item: own[T]) -> None:
        self.items.append(item)

    def pop(self: inout[Self]) -> T:
        return self.items.pop()

    def peek(self) -> borrow[T | None]:
        if not self.items:
            return None
        return self.items[-1]

    def size(self) -> int:
        return len(self.items)
"""
STACK_SAFE = [
    lines(
        "$s: PFX_Stack[int] = PFX_Stack()",
        "$s.push(NUM)",
        "$s.push(NUM)",
        "print($s.size())",
        "$top = $s.peek()",
        "if $top is not None:",
        "    print($top)",
        "print($s.pop(), $s.size())",
    ),
    lines(
        "$s: PFX_Stack[str] = PFX_Stack()",
        "$s.push(WORD)",
        "$s.push(WORD)",
        "$top = $s.peek()",
        "if $top is not None:",
        "    print($top)",
        "print($s.pop(), $s.size())",
    ),
    lines(
        "$s: PFX_Stack[Item] = PFX_Stack()",
        "$s.push(ITEM)",
        "$s.push(ITEM)",
        "print($s.size())",
        "$top = $s.peek()",
        "if $top is not None:",
        "    $top.n = NUM",
        "    print($top)",
        "print($s.pop(), $s.size())",
    ),
    lines(
        "$s: PFX_Stack[str] = PFX_Stack()",
        "$s.push(WORD)",
        "$s.push(WORD)",
        "$s.push(WORD)",
        "while $s.size() > 0:",
        "    print($s.pop())",
    ),
]
STACK_RISKY = [
    lines(
        "$s: PFX_Stack[Item] = PFX_Stack()",
        "$s.push(ITEM)",
        "$top = $s.peek()",
        "<<$s.push(ITEM)|$s.pop()|$s.items.clear()>>",
        "print($top)",
    ),
    lines("$s: PFX_Stack[Item] = PFX_Stack()", "$s.push(ITEM)", "for $x in $s.items:", "    $s.push($x)"),
    lines("$s: PFX_Stack[Item] = PFX_Stack()", "$it = ITEM", "$s.push($it)", "print($it)"),
]
STACK_TAIL = lines("print(NUM, NUM)")


def stacks(c: Ctx) -> Scenario:
    return scenario(c, Parts(STACK_TOP, STACK_SAFE, STACK_RISKY, STACK_TAIL))


COLLECTIONS_TOP = """def PFX_words(text: str) -> list[str]:
    return sorted(set(text.split()))
"""
COLLECTIONS_SAFE = [
    lines(
        "$a: set[int] = SET",
        "$b: set[int] = SET",
        "print($a | $b, $a & $b, $a - $b, $a ^ $b, len($a), NUM in $a, $a <= $b)",
    ),
    lines("$a: set[int] = SET", "$a.add(NUM)", "$a.discard(NUM)", "print($a, sorted($a), len($a))"),
    lines(
        "$a: set[int] = SET",
        "$f = frozenset($a)",
        "print($f | frozenset(SET), len($f), sorted($f), $f == frozenset($a))",
    ),
    lines('print(PFX_words("b a c a z"), sorted({WORD, WORD}))'),
    lines(
        '$b = b"ab" + bytes(INTS)',
        "print($b, len($b), $b[0], $b[1:], $b.hex(), NUM in $b, $b * 2)",
        "$t = 0",
        "for $x in $b:",
        "    $t += $x",
        "print($t, $b < b'b', bytes.fromhex('0a ff'))",
    ),
    lines(
        "$xs = INTS",
        "$ys = INTS",
        "$t: tuple[int, ...] = (*$xs, NUM)",
        '$d: dict[str, int] = {"a": 1}',
        'print([*$xs, 9, *$ys], $t, {*$xs, 7}, {**$d, "z": NUM}, [*"hi", *WORD])',
    ),
]
COLLECTIONS_RISKY = [
    lines("$a: set[int] = SET", "for $x in $a:", "    <<$a.add($x + 100)|$a.discard($x)|$a.clear()>>"),
    lines("$a: set[int] = SET", "$b = $a", "$a.add(1)", "print($b)"),
    lines("$rows = [ITEM]", "$more = [*$rows, ITEM]", "$more[0].n = 5", "print($rows, $more)"),
    lines("$a: set[int] = SET", "$f = frozenset($a)", "for $x in $f:", "    $a.add($x + 1)"),
    lines('$b = b"ab" + bytes(INTS)', "$s = $b[1:]", "$b += b'x'", "print($s, $b)"),
]
COLLECTIONS_TAIL = lines('print(PFX_words("z y x"))')


def collections(c: Ctx) -> Scenario:
    return scenario(c, Parts(COLLECTIONS_TOP, COLLECTIONS_SAFE, COLLECTIONS_RISKY, COLLECTIONS_TAIL))


MODEL_TOP = """class PFX_Rec(BaseModel):
    name: str = Field(min_length=1, max_length=4)
    n: int = Field(default=0, ge=0, le=100)
    tags: list[str] = []
"""
MODEL_SAFE = [
    lines(
        '$r = PFX_Rec(name=<<"ab"|"x"|"abcd">>, n=NUM)',
        "$r.n = NUM",
        "$r.tags.append(WORD)",
        "print($r, $r.n, $r.model_dump_json())",
    ),
    lines(
        "try:",
        '    print(PFX_Rec(name=<<""|"toolong"|"ok">>, n=<<5|150|-1>>))',
        "except ValidationError as $e:",
        "    print(str($e))",
    ),
    lines(
        '$r = PFX_Rec.model_validate_json(\'{"name": "ab", "n": NUM}\')',
        "print($r, $r.model_dump_json())",
    ),
    lines('$r = PFX_Rec(name=<<"ab"|"x">>)', '$u = $r.model_copy(update={"n": NUM}, deep=True)', "print($r.n, $u.n)"),
]
MODEL_RISKY = [
    lines('$r = PFX_Rec(name="ab")', "$u = $r.model_copy()", "$u.tags.append(WORD)", "print($r.tags, $u.tags)"),
    lines("$tags = [WORD]", '$r = PFX_Rec(name="ab", tags=$tags)', "$tags.append(WORD)", "print($r.tags, $tags)"),
]
MODEL_TAIL = lines('print(PFX_Rec(name="t", n=NUM))')


def models(c: Ctx) -> Scenario:
    return scenario(c, Parts(MODEL_TOP, MODEL_SAFE, MODEL_RISKY, MODEL_TAIL))


TYPES: list[Callable[[Ctx], Scenario]] = [tables, stacks, collections]
MODELS: list[Callable[[Ctx], Scenario]] = [models]
