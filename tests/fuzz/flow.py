from collections.abc import Callable

from fuzz.core import Ctx, Parts, Scenario, lines, scenario

FAILS_TOP = """class PFX_Fail(Exception):
    def __init__(self, code: int, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code: int = code
        self.detail: str = detail


class PFX_Missing(PFX_Fail):
    def __init__(self, what: str) -> None:
        super().__init__(404, what + " missing")
        self.what: str = what


def PFX_step(n: int, log: inout[list[str]]) -> int:
    try:
        if n % 4 == 1:
            raise PFX_Fail(n, "odd")
        if n % 4 == 2:
            raise PFX_Missing("n" + str(n))
        log.append("ok" + str(n))
        return n * 2
    except PFX_Missing as e:
        log.append(e.what)
        return -1
    except PFX_Fail as e:
        log.append(e.detail)
        raise
    finally:
        log.append("fin" + str(n))


def PFX_loop(xs: list[int]) -> int:
    total = 0
    for x in xs:
        try:
            if x % 3 == 0:
                continue
            if x > 7:
                break
            total += x
        finally:
            print("saw", x)
    return total


def PFX_value(n: int) -> int:
    try:
        return 12 // (n - 2)
    except ZeroDivisionError:
        return -1
    finally:
        print("done", n)
"""
TAGS_TOP = """

class PFX_Tags(ValueError):
    def __init__(self, tags: list[str]) -> None:
        super().__init__(len(tags))
        self.tags: list[str] = tags
"""
FAILS_SAFE = [
    lines(
        "$log: list[str] = []",
        "for $i in range(NUM):",
        "    try:",
        "        print(PFX_step($i, $log))",
        "    except PFX_Fail as $e:",
        '        print("fail", $e.code, $e.detail, $e)',
        "print($log)",
    ),
    lines("print(PFX_loop(INTS))"),
    lines("print(PFX_value(NUM))"),
    lines(
        "try:",
        "    try:",
        "        raise PFX_Fail(NUM, WORD)",
        "    finally:",
        '        print("inner")',
        "except PFX_Fail as $e:",
        "    print($e.code, $e.detail, str($e))",
    ),
    lines("try:", "    raise PFX_Missing(WORD)", "except PFX_Fail as $e:", "    print($e.code, $e.detail, $e)"),
    lines(
        "$items = INTS",
        "try:",
        "    $items.append(NUM)",
        "    print($items[NUM])",
        "except IndexError as $e:",
        '    print("index", $e)',
        "finally:",
        "    $items.append(9)",
        "    print($items)",
    ),
]
FAILS_RISKY = [
    lines(
        "$rows = [ITEM]",
        "$b = $rows[0]",
        "try:",
        "    print($b.n)",
        "finally:",
        "    $rows.append(ITEM)",
        "    print($b.n)",
    ),
    lines(
        "$rows = [ITEM]",
        "$b = $rows[0]",
        "try:",
        "    raise PFX_Fail(1, WORD)",
        "except PFX_Fail as $e:",
        "    $rows.clear()",
        "    print($b.name, $e)",
    ),
    lines(
        "$tags = [WORD]",
        "try:",
        "    raise PFX_Tags($tags)",
        "except PFX_Tags as $e:",
        "    print($tags, $e.tags)",
        need=(TAGS_TOP,),
    ),
]
FAILS_TAIL = lines("print(PFX_value(NUM))")


def exceptions(c: Ctx) -> Scenario:
    return scenario(c, Parts(FAILS_TOP, FAILS_SAFE, FAILS_RISKY, FAILS_TAIL))


TRUTH_TOP = """def PFX_label(name: str | None, count: int | None, tags: list[str] | None) -> str:
    text = name or "anon"
    total = 1 + (count or 3)
    return f"{text} {total} {len(tags or [])}"
"""
TRUTH_SAFE = [
    lines(
        '$s = <<""|WORD>>',
        "$o: str | None = <<None|WORD>>",
        'print($s or "anon", $o or "none", $o or $s or "z", len($s or "ab"))',
        "if $s and $o:",
        "    print($s, $o)",
        "print(1 if $o else 2, not $s)",
    ),
    lines(
        "$i = <<0|NUM>>",
        "$j: int | None = <<None|0|NUM>>",
        "$x: float | None = <<None|0.0|1.5>>",
        "print($i or 5, $j or 7, $x or 0.25)",
        "if $j:",
        "    print($j + 1)",
        "while $i:",
        "    $i -= 1",
        "print($i, not $j, not $x)",
    ),
    lines(
        "$xs: list[int] = <<[]|INTS>>",
        '$d: dict[str, int] = <<{}|{"a": 1}>>',
        'print("yes" if $xs else "no", not $d, $xs == [])',
        "while $xs:",
        "    print($xs.pop())",
    ),
    lines('print(PFX_label(<<None|WORD|"">>, <<None|0|NUM>>, <<None|[]|[WORD]>>))'),
]
TRUTH_RISKY = [
    lines("$a = INTS", "$b = INTS", "$r = $a or $b", "$r.append(1)", "print($a, $b, $r)"),
    lines("$it: Item | None = ITEM", "$z = $it or ITEM", "$z.n = 5", "print($it, $z)"),
    lines("$m: list[int] | None = INTS", "$r = $m or []", "$r.append(1)", "print($m, $r)"),
    lines("$a = INTS", "$r = $a and INTS", "print($a, $r)"),
]
TRUTH_TAIL = lines("print(PFX_label(None, None, None))")


def truth(c: Ctx) -> Scenario:
    return scenario(c, Parts(TRUTH_TOP, TRUTH_SAFE, TRUTH_RISKY, TRUTH_TAIL))


WITH_TOP = """class PFX_Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.depth: int = 0

    def __enter__(self: inout[Self]) -> Self:
        self.depth += 1
        print("enter", self.name, self.depth)
        return self

    def __exit__(self: inout[Self], exc_type: object, exc: object, tb: object) -> None:
        self.depth -= 1
        if exc_type is None:
            print("exit", self.name, self.depth)
        else:
            print("unwind", self.name, self.depth)


@contextmanager
def PFX_tagged(tag: str) -> Generator[str]:
    print("<" + tag + ">")
    yield tag.upper()
    print("</" + tag + ">")


def PFX_early(n: int) -> int:
    with PFX_Guard("early") as g:
        if n > 3:
            return n
        print("fell", g.name)
    return 0


def PFX_loop(n: int) -> None:
    for i in range(n):
        with PFX_tagged("l") as t:
            if i == 1:
                continue
            if i == 3:
                break
            print(t, i)
    print("loop done")


def PFX_fail(n: int) -> int:
    try:
        with PFX_Guard("f") as g:
            if n % 2 == 0:
                raise ValueError("boom")
            print("ok", g.name)
    except ValueError as e:
        print("caught", e)
        return -1
    return n
"""
FIRST_OF_TOP = """

@contextmanager
def PFX_first_of(rows: list[Item]) -> Generator[Item]:
    yield rows[0]
"""
SCOPE_TOP = """

@contextmanager
def PFX_scope(xs: list[int]) -> Generator[int]:
    yield len(xs)
    xs.append(0)
"""
WITH_SAFE = [
    lines("print(PFX_early(NUM))", "PFX_loop(NUM)", "print(PFX_fail(NUM))"),
    lines("with PFX_Guard(WORD) as $g, PFX_tagged(WORD) as $t:", "    print($g.name, $t, $g.depth)"),
    lines("with PFX_tagged(WORD) as $t:", "    with PFX_Guard($t) as $g:", "        print($g.name, $t)"),
    lines("$xs = INTS", "with PFX_tagged(WORD) as $t:", "    $xs.append(len($t))", "print($xs)"),
]
WITH_RISKY = [
    lines(
        "$rows = [ITEM]",
        "with PFX_first_of($rows) as $it:",
        "    <<$rows.clear()|$rows.append(ITEM)|$rows = []>>",
        "    print($it.n)",
        need=(FIRST_OF_TOP,),
    ),
    lines(
        "$xs = INTS",
        "with PFX_scope($xs) as $n:",
        "    $xs.clear()",
        "    print($xs, $n)",
        need=(SCOPE_TOP,),
    ),
    lines("with PFX_Guard(WORD) as $g:", "    pass", "print($g.depth)"),
    lines("$m = PFX_Guard(WORD)", "with $m as $g:", "    print($g.name)"),
]
WITH_TAIL = lines("PFX_loop(NUM)")


def with_blocks(c: Ctx) -> Scenario:
    return scenario(c, Parts(WITH_TOP, WITH_SAFE, WITH_RISKY, WITH_TAIL))


MATCH_TOP = """def PFX_kind(n: int) -> str:
    match n:
        case 0:
            return "zero"
        case 1 | 2 | 3:
            return "small"
        case big if big > 50:
            return f"big {big}"
        case other:
            return f"other {other}"


def PFX_cmd(text: str) -> int:
    match text:
        case "go":
            return 1
        case "stop":
            return 2
        case _:
            return 0


def PFX_point(p: tuple[int, int]) -> str:
    match p:
        case (0, 0):
            return "origin"
        case (0, y):
            return f"y axis {y}"
        case (x, 0) if x > 0:
            return f"positive x axis {x}"
        case (x, y) as whole:
            return f"{whole} {x + y}"


def PFX_maybe(x: int | None) -> int:
    match x:
        case None:
            return -1
        case 7:
            return 70
        case v:
            return v + 1


def PFX_item(it: Item) -> str:
    match it:
        case Item(name="a", n=n):
            return f"a {n}"
        case Item(n=0):
            return "zero"
        case Item(name=nm):
            return nm
"""
MATCH_SAFE = [
    lines("for $i in [0, NUM, 2, <<5|60>>]:", "    print(PFX_kind($i))"),
    lines('print(PFX_cmd(<<"go"|"stop"|WORD>>))'),
    lines("print(PFX_point((<<0|NUM>>, <<0|NUM>>)))"),
    lines("print(PFX_maybe(<<None|7|NUM>>))"),
    lines('print(PFX_item(Item(<<"a"|WORD>>, <<0|NUM>>)))'),
]
MATCH_RISKY = [
    lines("$xs = INTS", "match $xs:", "    case $moved:", "        $moved.append(1)", "print($xs)"),
    lines("$it = ITEM", "match $it:", "    case Item(name=$nm):", '        $it.name = "q"', "        print($nm)"),
    lines("$rows = [ITEM]", "match $rows:", "    case [$first]:", "        $rows.clear()", "        print($first.n)"),
]
MATCH_TAIL = lines("print(PFX_kind(NUM))")


def matches(c: Ctx) -> Scenario:
    return scenario(c, Parts(MATCH_TOP, MATCH_SAFE, MATCH_RISKY, MATCH_TAIL))


FLOW: list[Callable[[Ctx], Scenario]] = [exceptions, truth, with_blocks, matches]
