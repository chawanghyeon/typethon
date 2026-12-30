from collections.abc import Callable

from fuzz.core import Ctx, Scenario

TOP = """@dataclass
class PFX_Leaf:
    name: str
    tags: list[str]


@dataclass
class PFX_Node:
    name: str
    tags: list[str]
    after: PFX_Node | None = None
    twin: PFX_Node | None = None
    leaf: PFX_Leaf | None = None


def PFX_made(n: int) -> PFX_Node | None:
    if n < 0:
        return None
    return PFX_Node(f"m{n}", ["m"], PFX_made(n - 1), None if n % 2 else PFX_made(n - 3), PFX_Leaf("l", [str(n)]))
"""
GIVEN = ["PFX_Node", "PFX_Node | None", "PFX_Node | PFX_Leaf", "PFX_Node | PFX_Leaf | None"]
RESULT = "tuple[PFX_Node | None, list[str]]"
FIELDS = ["after", "twin"]
WAYS = 3
DEPTH = 2
HANDLERS = [["except ZeroDivisionError as e:", "    out.append(str(e))"], ["finally:"]]
MADE_AGAIN = ["    v = PFX_made(n - 1)", "    if v is None:", "        return None, out"]


class Body:
    def __init__(self, c: Ctx, waits: bool) -> None:
        self.c = c
        self.waits = waits
        self.lines: list[str] = []
        self.held: list[str] = []
        self.last = 0

    def add(self, depth: int, *text: str) -> None:
        self.lines += ["    " * depth + line for line in text]

    def node(self) -> str:
        return self.c.rng.choice(['PFX_Node("n", [WORD])', 'PFX_Node(WORD, [], PFX_Node("in", ["x"]))', "PFX_made(n)"])

    def change(self, v: str, depth: int) -> None:
        one, other = self.c.rng.sample(FIELDS, 2)
        shapes = [
            [f"{v}.tags = [WORD, str(n)]"],
            [f"{v}.tags.append(WORD)"],
            [f"{v}.name += WORD"],
            [f"{v}.{one} = {self.node()}"],
            [f"{v}.{one} = None"],
            [f"{v}.leaf = PFX_Leaf(WORD, {v}.tags.copy())"],
            [f"{v}.{one}, {v}.{other} = {v}.{other}, {v}.{one}"],
            [f"if {v}.{one} is not None:", f"    {v}.{one}.tags = [WORD]", f"    {v}.{one}.{other} = None"],
            [f"if {v}.leaf is not None and len({v}.leaf.tags) > n:", f"    {v}.leaf.tags = []"],
            [f"print(len({v}.tags), {v}.after is None, {v}.leaf)"],
        ]
        self.add(depth, *self.c.rng.choice(shapes))

    def take(self, v: str, depth: int) -> None:
        rest, field = self.c.fresh("rest"), self.c.rng.choice(FIELDS)
        self.add(depth, f"{rest}, {v}.{field} = {v}.{field}, {self.c.rng.choice(['None', self.node()])}")
        if self.c.rng.random() < 1 / WAYS:
            self.add(depth, f"if {rest} is not None:")
            self.change(rest, depth + 1)
        self.held.append(rest)

    def give(self, v: str, depth: int) -> None:
        held = self.c.rng.choice([v, "None", *self.held])
        ways = [f"return {v}, out", f"return {held}, out", f"return {v}.after, out", f"return None, {v}.tags"]
        ways += [f'raise ValueError("stop " + {v}.name)']
        self.add(depth, self.c.rng.choice(ways))

    def branch(self, v: str, depth: int) -> None:
        held = [*self.held]
        self.add(depth, f"if n % {self.c.rng.randint(2, 4)} == {self.c.rng.randint(0, 2)}:")
        self.block(v, depth + 1)
        if not self.last and self.c.rng.random() < 1 / 2:
            self.give(v, depth + 1)
        self.held = held

    def guarded(self, v: str, depth: int) -> None:
        held, handler = (
            [*self.held],
            self.c.rng.choice([["except ZeroDivisionError as e:", "    out.append(str(e))"], ["finally:"]]),
        )
        self.last += len(handler) == 1
        self.add(depth, "try:")
        self.block(v, depth + 1)
        self.last -= len(handler) == 1
        self.add(depth + 1, "out.append(str(12 // (n - 2)))")
        self.held = held
        self.add(depth, *handler)
        self.change(v, depth + 1)

    def walk(self, v: str, depth: int) -> None:
        cur, rest = self.c.fresh("cur"), self.c.fresh("rest")
        self.add(depth, f"{cur}, {v}.after = {v}.after, None", f"while {cur} is not None:")
        self.add(depth + 1, f"{rest}, {cur}.after = {cur}.after, None", f"if len({cur}.name) > n + 2:", "    break")
        self.change(cur, depth + 1)
        put = [f"{v}.twin = {cur}", f"done.append({cur})", f"out.append({cur}.name)", f"{cur}.after = {v}.twin"]
        self.add(depth + 1, self.c.rng.choice(put[:-1]), f"{cur} = {rest}")

    def block(self, v: str, depth: int) -> None:
        for _ in range(self.c.rng.randint(1, 3)):
            deep = [self.branch, self.guarded, self.walk] if depth < DEPTH + 1 else []
            self.c.rng.choice([self.change, self.change, self.take, *deep])(v, depth)
            if self.waits and self.c.rng.random() < 1 / 2:
                self.add(depth, "await asyncio.sleep(0)")

    def function(self, name: str, given: str) -> list[str]:
        self.add(0, f"{'async ' if self.waits else ''}def {name}(v: own[{given}], n: int) -> {RESULT}:")
        self.add(1, "out: list[str] = []", "done: list[PFX_Node] = []")
        if "None" in given:
            made = [["    return None, out"], ['    v = PFX_Node("n", [WORD])']]
            made += [] if "Leaf" in given else [MADE_AGAIN]
            self.add(1, "if v is None:", *self.c.rng.choice(made))
        if "Leaf" in given:
            self.add(1, "if isinstance(v, PFX_Leaf):", "    v.tags = [*v.tags, WORD]", "    return None, v.tags")
        self.block("v", 1)
        self.add(1, "print(done)")
        self.give("v", 1)
        return self.lines


def values(given: str) -> list[str]:
    nodes = ["PFX_Node(WORD, [WORD])", 'PFX_Node(WORD, [], PFX_Node("in", ["x"], PFX_Node("last", [])))']
    leaves = ["PFX_Leaf(WORD, [WORD])"] if "Leaf" in given else []
    return [*nodes, *leaves, *(["None", "PFX_made(3)"] if given == GIVEN[1] else ["None"] if "None" in given else [])]


def tried(name: str, value: str) -> list[str]:
    return ["try:", f"    print({name}({value}, n))", "except (ValueError, ZeroDivisionError) as e:", "    print(e)"]


def cancelled(name: str, value: str) -> list[str]:
    start = [f"task = asyncio.create_task({name}({value}, n))", "for _ in range(k):", "    await asyncio.sleep(0)"]
    end = ["except (ValueError, ZeroDivisionError) as e:", "    print(e)", "except asyncio.CancelledError:"]
    return [*start, "task.cancel()", "try:", "    print(await task)", *end, '    print("cancelled")']


def scenario(c: Ctx, waits: bool) -> Scenario:
    top, run = [TOP], [f"{'async ' if waits else ''}def PFX_run() -> None:"]
    for given in c.rng.sample(GIVEN, 2):
        name = "PFX_" + c.fresh("own")
        top.append("\n".join(Body(c, waits).function(name, given)) + "\n")
        for value in values(given):
            loops = ["for n in range(4):", *(["    for k in (0, 1, 2, 9):"] if waits else [])]
            calls = cancelled(name, value) if waits else tried(name, value)
            run += ["    " + line for line in [*loops, *("    " * len(loops) + line for line in calls)]]
    text = "\n\n".join(top) + "\n\n" + "\n".join(run) + "\n"
    filled = "\n".join(c.fill(line, {}) for line in text.split("\n"))
    return Scenario(filled, f"{'await ' if waits else ''}{c.p}_run()")


def owners(c: Ctx) -> Scenario:
    return scenario(c, False)


def waiting(c: Ctx) -> Scenario:
    return scenario(c, True)


OWNERS: list[Callable[[Ctx], Scenario]] = [owners]
WAITING: list[Callable[[Ctx], Scenario]] = [waiting]
