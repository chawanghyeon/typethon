import ast

from typethon.libraries.argparse.flow import Flow
from typethon.libraries.argparse.source import Generated, Known
from typethon.libraries.argparse.values import Function
from typethon.syntax.calls import called_name, method_call
from typethon.syntax.expressions import string_literal
from typethon.syntax.walk import children

Tested = list[tuple[str, frozenset[int]]]
Place = tuple[int, str]
GATHERS = ("sorted", "list", "tuple", "set", "frozenset")


def words_in(e: ast.AST) -> list[str]:
    if isinstance(e, ast.MatchOr):
        return [word for p in e.patterns for word in words_in(p) or [""]]
    if isinstance(e, ast.Tuple | ast.List | ast.Set):
        return [word for item in e.elts for word in words_in(item) or [""]]
    value = e.value if isinstance(e, ast.MatchValue) else e
    text = string_literal(value) if isinstance(value, ast.expr) else None
    return [] if text is None else [text]


class Commands:
    def __init__(self, flow: Flow, generated: Generated) -> None:
        self.flow = flow
        self.generated = generated
        self.passed: dict[Place, list[frozenset[int] | Place | None]] = {}
        for function, name, parser in flow.handled:
            index = generated.indices.get(id(parser))
            self.passed.setdefault((id(function), name), []).append(None if index is None else frozenset({index}))
        for scope in flow.scopes:
            for part in children(scope):
                self.follow(part, scope, [])
        self.places = self.settled()

    def settled(self) -> dict[Place, frozenset[int] | None]:
        found: dict[Place, frozenset[int] | None] = dict.fromkeys(self.passed, frozenset())
        changed = True
        while changed:
            changed = False
            for place, sources in self.passed.items():
                given = [found.get(s) if isinstance(s, tuple) else s for s in sources]
                known = [parsers for parsers in given if parsers is not None]
                joined = frozenset[int]().union(*known) if len(known) == len(given) else None
                changed = changed or joined != found[place]
                found[place] = joined
        return found

    def of(self, scope: Function) -> Tested:
        return [(name, parsers) for (owner, name), parsers in self.places.items() if owner == id(scope) and parsers]

    def fields(self, parsers: frozenset[int]) -> dict[str, Known]:
        first, *others = [self.generated.known[p] for p in sorted(parsers)]
        return {name: known for name, known in first.items() if all(fields.get(name) == known for fields in others)}

    def chosen(self, subject: ast.expr, words: list[str]) -> Tested:
        if not words or not isinstance(subject, ast.Attribute) or not isinstance(subject.value, ast.Name):
            return []
        given = [self.generated.commands.get((subject.attr, word)) for word in words]
        known = [parsers for parsers in given if parsers]
        return [(subject.value.id, frozenset().union(*known))] if len(known) == len(given) else []

    def tested(self, test: ast.expr) -> Tested:
        if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
            return [held for part in test.values for held in self.tested(part)]
        if not isinstance(test, ast.Compare) or len(test.ops) != 1:
            return []
        given, wanted = test.comparators[0], ast.Eq if string_literal(test.comparators[0]) is not None else ast.In
        return self.chosen(test.left, words_in(given)) if isinstance(test.ops[0], wanted) else []

    def follow(self, node: ast.AST, scope: ast.AST, held: Tested) -> None:
        if isinstance(node, Function | ast.ClassDef | ast.Lambda):
            return
        if isinstance(node, ast.Call):
            self.call(node, scope, held)
        if isinstance(node, ast.If):
            for part in node.body:
                self.follow(part, scope, [*held, *self.tested(node.test)])
        elif isinstance(node, ast.Match):
            for case in node.cases:
                self.follow(case, scope, [*held, *self.chosen(node.subject, words_in(case.pattern))])
        rest = [node.test, *node.orelse] if isinstance(node, ast.If) else children(node)
        for part in [node.subject] if isinstance(node, ast.Match) else rest:
            self.follow(part, scope, held)

    def call(self, node: ast.Call, scope: ast.AST, held: Tested) -> None:
        for function, position, value in self.flow.namespaces(node, scope):
            name = self.flow.parameter(function, position)
            if name is None:
                continue
            source: frozenset[int] | Place | None = None
            if isinstance(value, ast.Name):
                tests = [parsers for tested, parsers in held if tested == value.id]
                source = tests[-1] if tests else (id(scope), value.id)
            self.passed.setdefault((id(function), name), []).append(source)


def rows_of(e: ast.expr, constants: dict[str, ast.expr]) -> list[ast.expr]:
    e = constants.get(e.id, e) if isinstance(e, ast.Name) else e
    if isinstance(e, ast.Call) and called_name(e) in GATHERS and len(e.args) == 1:
        return rows_of(e.args[0], constants)
    method = method_call(e)
    if method is not None and method[1].attr in ("keys", "items") and not method[0].args:
        table = method[1].value
        table = constants.get(table.id, table) if isinstance(table, ast.Name) else table
        pairs = zip(table.keys, table.values, strict=True) if isinstance(table, ast.Dict) else ()
        rows = [k if method[1].attr == "keys" else ast.Tuple([k, v], ast.Load()) for k, v in pairs if k is not None]
        return rows if isinstance(table, ast.Dict) and len(rows) == len(table.keys) else []
    if isinstance(e, ast.Dict):
        return [] if None in e.keys else [k for k in e.keys if k is not None]
    return e.elts if isinstance(e, ast.List | ast.Tuple | ast.Set) else []


def loop_words(target: ast.expr, rows: list[ast.expr]) -> dict[str, list[str]]:
    if isinstance(target, ast.Name):
        texts = [text for row in rows if (text := string_literal(row)) is not None]
        return {target.id: list(dict.fromkeys(texts))} if texts and len(texts) == len(rows) else {}
    found: dict[str, list[str]] = {}
    for at, part in enumerate(target.elts if isinstance(target, ast.Tuple) else []):
        columns = [row.elts[at] for row in rows if isinstance(row, ast.Tuple | ast.List) and at < len(row.elts)]
        found |= loop_words(part, columns) if len(columns) == len(rows) else {}
    return found
