import ast
from collections.abc import Callable, Collection, Mapping
from dataclasses import replace

from typethon.expand.library_definitions import own_copy
from typethon.expand.library_uses import expression
from typethon.libraries.collections.factories import (
    BUILTIN_HEADS,
    CLONE,
    EXTRA_VARS,
    HEADS,
    LIBRARY_HEADS,
    NUMBERS,
    TEMPLATE,
    VALUE_VARS,
    Factory,
    bind_pattern,
    builtin_factory,
    display_type,
    shifted,
    specialized,
    value_type,
)
from typethon.middle.library import Forms, Key, Rewriting, Template
from typethon.syntax.astutil import placed, source_text, tree_text
from typethon.syntax.calls import sole_argument
from typethon.syntax.comprehensions import items_written
from typethon.syntax.declarations import classes_by_name, definition_names
from typethon.syntax.expressions import named
from typethon.syntax.names import names_within
from typethon.syntax.new_nodes import called, loaded, tuple_of
from typethon.syntax.scopes import NameMap
from typethon.syntax.walk import Transformer, copied, walk
from typethon.validate.builtin_names import BUILTINS

MODULE = "collections"
DEFAULTDICT = (MODULE, TEMPLATE)
REPLACED = frozenset({TEMPLATE, "made", "FACTORY"})
ELSEWHERE = (
    "a class of a library, as `asyncio.Lock`, has no factory here: write `d: dict[K, V] = {}` and "
    "`d.setdefault(key, make())`"
)
FACTORIES = (
    "int, float, str, bool, bytes, list[T], set[T], dict[K, V], deque[T], Counter[T], OrderedDict[K, V], "
    "Decimal, Fraction, timedelta, a class of this module that takes no arguments, or a function or lambda of this "
    "module that makes the value; " + ELSEWHERE
)
LAMBDA_ADVICE = (
    "a lambda that makes the values is a call of a class of this module or of `defaultdict`, or a literal such as "
    "`[]`, `[0]`, `0`, `{}` or `[0] * 3`, because typethon needs the type of what it makes; " + ELSEWHERE
)
OVERLAP = (
    "the program makes values of type `{head}` in two ways, and only an assignment such as "
    "`d: defaultdict[K, {head}] = defaultdict(...)` tells which one an annotation means; make them in one way"
)


def counter_arguments(call: ast.Call) -> str | None:
    if len(call.args) + (1 if call.keywords else 0) > 1 or any(k.arg is None for k in call.keywords):
        return "`Counter` takes one iterable or mapping, or keywords, and not both"
    if call.keywords:
        given = ast.Dict([], [])
        for k in call.keywords:
            given.keys.append(placed(ast.Constant(k.arg), k))
            given.values.append(k.value)
        call.args = [placed(given, call)]
        call.keywords = []
    elif call.args:
        call.args = [items_written(call.args[0])]
    return None


def chain_arguments(call: ast.Call) -> str | None:
    if call.keywords:
        return "`ChainMap` takes mappings, as `ChainMap(first, second)`; it has no keywords"
    if call.args:
        call.args = [placed(ast.List(call.args, ast.Load()), call)]
    return None


class Plain(Transformer):
    def __init__(self, target: Callable[[ast.expr], Key | None]) -> None:
        self.target = target

    def of(self, node: ast.expr) -> ast.expr:
        return expression(self.visit(copied(node)))

    def visit_Name(self, node: ast.Name | ast.Attribute) -> ast.expr:
        key = self.target(node)
        return expression(self.generic_visit(node)) if key is None else loaded(key[1], node)

    visit_Attribute = visit_Name


def top_level_names(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.Import | ast.ImportFrom):
            names |= {(a.asname or a.name).partition(".")[0] for a in stmt.names}
        elif isinstance(stmt, ast.Assign | ast.AnnAssign):
            names |= {n.id for n in names_within(stmt) if isinstance(n.ctx, ast.Store)}
    return names | definition_names(tree.body)


def outside_names(body: ast.expr, known: Collection[str]) -> list[str]:
    names = names_within(body)
    read = {n.id for n in names if isinstance(n.ctx, ast.Load)}
    bound = {n.id for n in names if isinstance(n.ctx, ast.Store)}
    return sorted(read - bound - set(known) - BUILTINS - set(BUILTIN_HEADS))


def takes_nothing(args: ast.arguments) -> bool:
    return not (args.args or args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg)


class CollectionsForms(Forms):
    def __init__(self, program: Rewriting, tree: ast.Module) -> None:
        super().__init__(program, tree)
        self.classes: dict[str, ast.ClassDef] = classes_by_name(tree.body)
        self.origins = {
            a.asname or a.name: (s.module, a.name) for s in tree.body if isinstance(s, ast.ImportFrom) for a in s.names
        }
        self.top_names = top_level_names(tree)
        self.factories: dict[str, Factory] = {}
        self.makers: dict[str, list[Factory]] = {}
        self.wanted: Factory | None = None
        self.outer: Factory | None = None

    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        if name == TEMPLATE:
            return self.defaulted(node)
        prepare = {"Counter": counter_arguments, "ChainMap": chain_arguments}.get(name)
        problem = None if prepare is None else prepare(node)
        return None if problem is None else self.program.refused(node, problem)

    def subscript(self, node: ast.Subscript, name: str) -> ast.expr | None:
        return self.defaulted_type(node) if name == TEMPLATE else None

    def before_annotation(self, value: ast.expr | None) -> None:
        maker = self.maker_in(value)
        found = None if maker is None else self.factory_for(maker)
        self.outer, self.wanted = self.wanted, found if isinstance(found, Factory) else None

    def after_annotation(self) -> None:
        self.wanted = self.outer

    def template(self, copies: Collection[str]) -> Template | None:
        made = [self.factories[name] for name in copies]
        if not made:
            return None
        heads = [f.head for f in made if f.builtin and f.head in LIBRARY_HEADS]
        needs = (*heads, *VALUE_VARS[1 : max(len(f.free) for f in made)])
        return Template(TEMPLATE, needs, REPLACED, self.default_dicts)

    def default_dicts(
        self, template: ast.stmt, copies: Mapping[str, str], renames: Mapping[str, str]
    ) -> list[ast.stmt]:
        plain = own_copy(template, {name: made for name, made in renames.items() if name != VALUE_VARS[0]})
        assert isinstance(plain, ast.ClassDef)
        ordered = sorted(copies, key=lambda name: (not self.factories[name].builtin, name))
        return [specialized(plain, self.factories[name], copies[name], renames) for name in ordered]

    def start(self, tree: ast.Module) -> None:
        for node in walk(tree):
            maker = self.maker_in(node)
            if maker is not None:
                self.factory_for(maker)

    def maker_in(self, e: ast.AST | None) -> ast.expr | None:
        return sole_argument(e) if isinstance(e, ast.Call) and self.program.target(e.func) == DEFAULTDICT else None

    def clone(self, factory: Factory) -> str:
        self.factories[CLONE + factory.key] = factory
        value = NameMap({name: f"{{{k}}}" for k, name in enumerate(factory.free, 1)}).visit(copied(factory.view))
        return self.program.copy_of(DEFAULTDICT, CLONE + factory.key, f"{TEMPLATE}[{{0}}, {tree_text(value)}]")

    def head_of(self, e: ast.expr) -> str | None:
        imported = self.program.target(e)
        if isinstance(e, ast.Name) and e.id in BUILTIN_HEADS and imported is None:
            return e.id
        return imported[1] if imported is not None and imported[0] == MODULE and imported[1] in LIBRARY_HEADS else None

    def annotated_head(self, e: ast.expr) -> str | None:
        inner = e.value if isinstance(e, ast.Subscript) else e
        key = self.program.target(inner)
        if key is not None:
            return key[1]
        return inner.id if isinstance(inner, ast.Name) else None

    def factory_for(self, e: ast.expr) -> Factory | str:
        made = self.made_factory(e)
        if isinstance(made, str):
            return made
        held = self.makers.setdefault(made.head, [])
        for other in held:
            if other.builtin == made.builtin and other.sign == made.sign:
                return other
        made = replace(made, index=sum(1 for other in held if not other.builtin))
        held.append(made)
        return made

    def made_factory(self, e: ast.expr) -> Factory | str:
        head = self.head_of(e)
        if head is not None:
            return builtin_factory(head)
        number = self.number_named(e)
        if number is not None:
            made = placed(ast.Call(copied(e), [], []), e)
            return self.number_factory(number, e, made, f"<class '{NUMBERS[number]}.{number}'>")
        if isinstance(e, ast.Lambda):
            return self.lambda_factory(e)
        if isinstance(e, ast.Name) and e.id in self.classes:
            return self.class_factory(e)
        if named(e, self.program.functions):
            return self.function_factory(self.program.functions[e.id], e)
        return FACTORIES

    def number_named(self, e: ast.expr) -> str | None:
        origin = self.program.target(e) or self.origins.get(e.id if isinstance(e, ast.Name) else "")
        return origin[1] if origin is not None and NUMBERS.get(origin[1]) == origin[0] else None

    def number_factory(self, head: str, e: ast.expr, made: ast.Call, shown: str | None) -> Factory:
        rewritten = expression(self.program.visit(copied(e))), expression(self.program.visit(copied(made)))
        return Factory(head, loaded(head, e), rewritten[0], (), rewritten[1], shown, False)

    def class_factory(self, e: ast.Name) -> Factory | str:
        if any(isinstance(base, ast.Subscript) for base in self.classes[e.id].bases):
            return f"`{e.id}` is a generic class, which has no one type for its values"
        view = loaded(e.id, e)
        made = placed(ast.Call(copied(view), [], []), e)
        return Factory(e.id, view, copied(view), (), made, f"<class '__main__.{e.id}'>", False)

    def function_factory(self, f: ast.FunctionDef, e: ast.Name) -> Factory | str:
        returns = f.returns
        head = self.annotated_head(returns) if returns is not None else None
        if returns is None or f.decorator_list or not takes_nothing(f.args):
            return f"`{f.name}` makes the values, so it takes no arguments and names its return type"
        if head is None:
            return f"`{f.name}` makes a `{source_text(returns)}`, which has no factory here; {ELSEWHERE}"
        view = Plain(self.program.target).of(returns)
        value = expression(self.program.visit(copied(returns)))
        made = placed(ast.Call(loaded(f.name, e), [], []), e)
        return Factory(head, view, value, (), made, None, False)

    def lambda_factory(self, e: ast.Lambda) -> Factory | str:
        if not takes_nothing(e.args):
            return "a lambda that makes the values takes no parameters"
        outside = outside_names(e.body, self.top_names)
        if outside:
            return (
                f"the lambda reads `{outside[0]}`, which it is called with long after the function that set it "
                "returned; read only names defined at the top of the module"
            )
        found = self.value_pattern(e.body)
        if isinstance(found, str):
            return found
        view, free, head = found
        if head in NUMBERS and isinstance(e.body, ast.Call):
            return self.number_factory(head, e.body.func, e.body, None)
        plain = Plain(self.program.target).of(e.body)
        builtin = builtin_factory(head) if head in HEADS else None
        if builtin is not None and builtin.sign == ast.dump(view) + ast.dump(plain):
            return builtin
        made = expression(self.program.visit(copied(e.body)))
        value, self.wanted = self.valued(view), None
        return Factory(head, view, value, free, made, None, False)

    def valued(self, view: ast.expr) -> ast.expr:
        if isinstance(view, ast.Subscript) and named(view.value, (TEMPLATE,)):
            return self.defaulted_type(copied(view))
        return expression(self.program.visit(copied(view)))

    def value_pattern(self, body: ast.expr) -> tuple[ast.expr, tuple[str, ...], str] | str:
        shown = display_type(body)
        if shown is not None:
            return value_type(shown[0]), shown[1], shown[0].partition("[")[0]
        if not isinstance(body, ast.Call):
            return LAMBDA_ADVICE
        return self.called_pattern(body)

    def called_pattern(self, body: ast.Call) -> tuple[ast.expr, tuple[str, ...], str] | str:
        if self.program.target(body.func) == DEFAULTDICT and len(body.args) == 1 and not body.keywords:
            return self.nested_pattern(body.args[0])
        head = self.head_of(body.func)
        if head is not None and not body.args and not body.keywords:
            made = builtin_factory(head)
            return made.view, made.free, head
        number = self.number_named(body.func)
        if number is not None:
            return loaded(number, body), (), number
        if isinstance(body.func, ast.Name) and isinstance(self.classes.get(body.func.id), ast.ClassDef):
            return self.class_pattern(body.func)
        return LAMBDA_ADVICE

    def class_pattern(self, e: ast.Name) -> tuple[ast.expr, tuple[str, ...], str] | str:
        made = self.class_factory(e)
        return made if isinstance(made, str) else (made.view, made.free, made.head)

    def nested_pattern(self, inner_factory: ast.expr) -> tuple[ast.expr, tuple[str, ...], str] | str:
        inner = self.factory_for(inner_factory)
        if isinstance(inner, str):
            return inner
        self.wanted = inner
        moved = shifted(inner.view, inner.free)
        if moved is None:
            return "`defaultdict` of `defaultdict` is nested too deeply to give each level a type of its own"
        parts = ast.Tuple([ast.Name(EXTRA_VARS[0], ast.Load()), moved[0]], ast.Load())
        view = ast.Subscript(ast.Name("defaultdict", ast.Load()), parts, ast.Load())
        return view, (EXTRA_VARS[0], *moved[1]), "defaultdict"

    def type_factory(self, value: ast.expr) -> tuple[Factory, dict[str, ast.expr]] | str:
        plain = Plain(self.program.target).of(value)
        head = self.annotated_head(plain) or ""
        fallback = [builtin_factory(head)] if head in HEADS else []
        fits: list[tuple[Factory, dict[str, ast.expr]]] = []
        for factory in self.makers.get(head) or fallback:
            bound: dict[str, ast.expr] = {}
            if bind_pattern(factory.view, plain, factory.free, bound):
                fits.append((factory, bound))
        chosen = [found for found in fits if found[0] is self.wanted] or fits
        if not chosen:
            return "it takes a value type `V` that a factory makes: " + FACTORIES
        return chosen[0] if len(chosen) == 1 else OVERLAP.format(head=head)

    def defaulted(self, node: ast.Call) -> ast.expr:
        found = self.factory_for(node.args[0]) if len(node.args) == 1 and not node.keywords else FACTORIES
        if isinstance(found, str):
            return self.program.refused(node, f"`defaultdict` takes one factory: {found}")
        return called(self.clone(found), [], node)

    def defaulted_type(self, node: ast.Subscript) -> ast.expr:
        parts = node.slice.elts if isinstance(node.slice, ast.Tuple) else []
        found = self.type_factory(parts[1]) if len(parts) == 2 else "it takes the type of its keys and its values"
        if isinstance(found, str):
            return self.program.refused(node, f"`defaultdict[K, V]`: {found}")
        factory, bound = found
        inner = [expression(self.program.visit(p)) for p in [parts[0], *(bound[v] for v in factory.free)]]
        return placed(ast.Subscript(loaded(self.clone(factory), node), tuple_of(inner, node), ast.Load()), node)
