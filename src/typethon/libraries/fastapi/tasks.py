import ast
import copy
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.fastapi.names import V
from typethon.libraries.fastapi.params import Function, Unit, field_type, is_mutable, signature
from typethon.middle.natives import HIDDEN
from typethon.syntax.arguments import fixed_parameters
from typethon.syntax.astutil import placed, tree_text
from typethon.syntax.contracts import INOUT, contract_of, mode_of
from typethon.syntax.expressions import literal_type_name
from typethon.syntax.new_nodes import loaded, subscripted
from typethon.syntax.statements import assigned_name
from typethon.syntax.walk import Transformer, walk

TASKS = "WebTasks"


def takes_tasks(arg: ast.arg, unit: Unit) -> bool:
    return arg.annotation is not None and unit.imports.web_name(arg.annotation) == "BackgroundTasks"


@dataclass
class Scheduled:
    unit: Unit
    targets: dict[str, Function] = field(default_factory=dict)
    used: bool = False
    after: bool = False

    def number(self, e: ast.expr) -> int:
        found = self.unit.defined(e)
        if not isinstance(found, ast.FunctionDef | ast.AsyncFunctionDef):
            raise error_at(e, Code.INVALID_ARGUMENTS, "`add_task` takes a function of this program, then its arguments")
        typed(found)
        self.targets.setdefault(found.name, found)
        return list(self.targets).index(found.name) + 1

    def call_of(self, node: ast.Call) -> tuple[int, ast.Call]:
        number = self.number(node.args[0])
        self.used = True
        return number, placed(ast.Call(loaded(f"WebCall{number}", node), node.args[1:], node.keywords), node)

    def made_names(self, function: Function) -> set[str]:
        found: set[str] = set()
        for n in walk(function):
            name = assigned_name(n)
            if name is not None and isinstance(n, ast.Assign | ast.AnnAssign) and isinstance(n.value, ast.Call):
                found |= {name} if self.unit.imports.web_name(n.value.func) == "BackgroundTasks" else set()
        return found

    def lower(self, function: Function) -> None:
        given = fixed_parameters(function.args)
        params = {arg.arg for arg in given if takes_tasks(arg, self.unit)}
        names = params | self.made_names(function)
        if names:
            self.used = True
            Added(self, names).visit(function)
        for arg in given:
            if arg.arg in params and arg.annotation is not None:
                arg.annotation = subscripted("inout", loaded(TASKS, arg.annotation))

    def source(self) -> str:
        calls = [call_class(i, node, self.unit) for i, node in enumerate(self.targets.values(), 1)]
        numbers = range(1, len(calls) + 1)
        fields = [f"        self.calls{i}: list[WebCall{i}] = []" for i in numbers]
        head = [f"class {TASKS}:", "    def __init__(self) -> None:", "        self.order: list[int] = []", *fields]
        adds = [
            f"    def add{i}(self: inout[Self], call: own[WebCall{i}]) -> None:\n"
            f"        self.order.append({i})\n        self.calls{i}.append(call)"
            for i in numbers
        ]
        counts = [f"    at{i} = 0" for i in numbers]
        steps = [self.step(i, node) for i, node in enumerate(self.targets.values(), 1)]
        loop = ["    for kind in tasks.order:", *steps] if steps else ["    pass"]
        run = [f"async def {V}run_tasks(tasks: own[{TASKS}]) -> None:", *counts, *loop]
        text = "\n\n".join([*calls, "\n".join(head), *adds]) + "\n\n\n" + "\n".join(run) + "\n"
        return text + (self.given_to_responses(numbers) if self.after else "")

    def given_to_responses(self, numbers: range) -> str:
        singles = [
            f"def {V}task{i}(call: own[WebCall{i}]) -> {TASKS}:\n"
            f"    tasks = {TASKS}()\n    tasks.add{i}(call)\n    return tasks"
            for i in numbers
        ]
        head = f"def {V}background(response: own[WebResponse], tasks: own[{TASKS}]) -> WebResponse:"
        after = [head, f"    asyncio.create_task({V}run_tasks(tasks))", "    return response"]
        held = (
            f"def {V}held(response: own[WebResponse], tasks: own[{TASKS}], kept: inout[list[{TASKS}]]) -> WebResponse:"
        )
        later = [held, "    kept.append(tasks)", "    return response"]
        return "\n\n" + "\n\n\n".join([*singles, "\n".join(after), "\n".join(later)]) + "\n"

    def step(self, i: int, node: Function) -> str:
        call = f"tasks.calls{i}[at{i} - 1]"
        first = len(node.args.posonlyargs)
        given = ", ".join(handed(arg, call, n >= first) for n, (arg, _) in enumerate(signature(node)))
        run = f"{'await ' if isinstance(node, ast.AsyncFunctionDef) else ''}{node.name}({given})"
        return f"        if kind == {i}:\n            at{i} += 1\n            {run}"


def typed(function: Function) -> None:
    for arg, default in signature(function):
        if arg.annotation is not None:
            continue
        kind = literal_type_name(default)
        if kind is None:
            raise error_at(
                arg,
                Code.MISSING_ANNOTATION,
                f"`{arg.arg}` needs a type: `add_task` keeps its value in a class made from `{function.name}`",
                help_only(f"write the type of `{arg.arg}`"),
            )
        arg.annotation = loaded(kind, arg)


def call_class(i: int, node: Function, unit: Unit) -> str:
    params, stores = [], []
    for arg, default in signature(node):
        assert arg.annotation is not None
        held = contract_of(arg.annotation)[1]
        text = tree_text(held)
        kept = f"own[{text}]" if is_mutable(field_type(held, unit)) else text
        params.append(f"{arg.arg}: {kept}" + ("" if default is None else f" = {tree_text(default)}"))
        stores.append(f"        self.{arg.arg}: {text} = {arg.arg}")
    if node.args.kwonlyargs:
        params.insert(len(params) - len(node.args.kwonlyargs), "*")
    if node.args.posonlyargs:
        params.insert(len(node.args.posonlyargs), "/")
    head = f"    def __init__({', '.join(['self', *params])}) -> None:"
    return "\n".join([f"class WebCall{i}:", head, *(stores or ["        self.none: int = 0"])])


def handed(arg: ast.arg, call: str, by_name: bool) -> str:
    assert arg.annotation is not None
    value = f"{call}.{arg.arg}"
    given = value if mode_of(arg.annotation) == INOUT else f"{HIDDEN}copy({value})"
    return f"{arg.arg}={given}" if by_name else given


class Added(Transformer):
    def __init__(self, scheduled: Scheduled, names: set[str]) -> None:
        self.scheduled = scheduled
        self.names = names

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        func = node.func
        if not (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in self.names):
            return node
        if func.attr != "add_task" or not node.args:
            raise error_at(
                node, Code.UNSUPPORTED_SYNTAX, "`BackgroundTasks` has `add_task`", help_only("call `add_task(f, ...)`")
            )
        number, made = self.scheduled.call_of(node)
        target = placed(ast.Attribute(copy.copy(func.value), f"add{number}", ast.Load()), func)
        return placed(ast.Call(target, [made], []), node)
