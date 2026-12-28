import ast
import re
import tokenize

from typethon.diagnostics.errors import Edit, Span, deleted_lines, replaced, source_lines
from typethon.syntax.expressions import is_none
from typethon.syntax.flow import has_yield, may_fall_off, stops_while
from typethon.syntax.names import names_within
from typethon.syntax.rebinding import Step, end, function_path, path_to, start
from typethon.syntax.scopes import bound_in, bound_names, global_names
from typethon.syntax.walk import own_nodes, walk

TEXT_TOKENS = ("STRING", "FSTRING_MIDDLE")
CHAINED = re.compile(r"\s*(else|elif)\b")


def first_line(stmt: ast.stmt) -> int:
    return min([stmt.lineno, *(d.lineno for d in getattr(stmt, "decorator_list", []))])


def last_line(stmt: ast.stmt) -> int:
    return stmt.end_lineno or stmt.lineno


def dumped(stmts: list[ast.stmt]) -> list[str]:
    return [ast.dump(s) for s in stmts]


def joined(lines: list[str]) -> str:
    return "".join(f"{line}\n" for line in lines)


def inside_texts(lines: list[str]) -> set[int]:
    tokens = tokenize.generate_tokens(iter(joined(lines).splitlines(keepends=True)).__next__)
    texts = [t for t in tokens if tokenize.tok_name[t.type] in TEXT_TOKENS]
    return {line for t in texts for line in range(t.start[0] + 1, t.end[0] + 1)}


class Branches:
    def __init__(self, lines: list[str], held: ast.If | ast.With | ast.Try, alone: bool) -> None:
        self.lines, self.held, self.alone = lines, held, alone
        self.indent = lines[held.lineno - 1][: held.col_offset]
        self.follows = self.continues(held)

    def continues(self, stmt: ast.stmt) -> bool:
        return isinstance(stmt, ast.If) and self.lines[stmt.lineno - 1][stmt.col_offset :].startswith("elif")

    def beside_header(self, stmts: list[ast.stmt]) -> str | None:
        line = self.lines[first_line(stmts[0]) - 1].encode()
        before, rest = line[: stmts[0].col_offset], line[stmts[0].col_offset :]
        return rest.decode() if before.strip() else None

    def below(self, stmts: list[ast.stmt]) -> list[str]:
        return self.lines[first_line(stmts[0]) : last_line(stmts[-1])]

    def outdented(self, stmts: list[ast.stmt], extra: int) -> list[str]:
        lines, texts = self.written(stmts), inside_texts(self.lines)
        first = last_line(stmts[-1]) - len(lines) + 1
        shorter = [line[extra:] if not line[:extra].strip() else line.lstrip() for line in lines]
        return [old if i in texts else new for i, (old, new) in enumerate(zip(lines, shorter, strict=True), first)]

    def written(self, stmts: list[ast.stmt]) -> list[str]:
        first = first_line(stmts[0]) - 1
        while self.lines[first - 1].strip().startswith("#") or not self.lines[first - 1].strip():
            first -= 1
        return self.lines[first : last_line(stmts[-1])]

    def moved_out(self, stmts: list[ast.stmt]) -> str | None:
        beside, extra = self.beside_header(stmts), stmts[0].col_offset - len(self.indent)
        if beside is not None:
            lines = [self.indent + beside, *self.below(stmts)]
        else:
            lines = self.outdented(stmts, extra)
        text = joined(lines)
        try:
            body = ast.parse(f"if 1:\n{text}" if self.indent else text).body
        except SyntaxError:
            return None
        made = body[0].body if self.indent and isinstance(body[0], ast.If) else body
        return text if dumped(made) == dumped(stmts) else None

    def when_true(self) -> str | None:
        if not self.follows:
            return self.moved_out(self.held.body)
        beside = self.beside_header(self.held.body)
        if beside is None:
            return joined([f"{self.indent}else:", *self.written(self.held.body)])
        return joined([f"{self.indent}else: {beside}", *self.below(self.held.body)])

    def when_false(self) -> str | None:
        rest = self.held.orelse if isinstance(self.held, ast.If) else []
        if not rest:
            return f"{self.indent}pass\n" if self.alone and not self.follows else ""
        if not self.follows and not self.continues(rest[0]):
            return self.moved_out(rest)
        above = range(first_line(rest[0]) - 1, 0, -1)
        header = next(i for i in above if CHAINED.match(self.lines[i]))
        lines = self.lines[header : last_line(rest[-1])]
        return joined(lines if self.follows else [self.indent + lines[0].lstrip().removeprefix("el"), *lines[1:]])


def written_at(source: str, stmt: ast.stmt) -> Step | None:
    path = path_to(ast.parse(source), start(stmt))
    return path[-1] if path and start(path[-1].stmt) == start(stmt) else None


def left_with(at: Step, runs: list[ast.stmt], text: str | None) -> Edit | None:
    last = after_end(at.block[at.index :], runs)
    return None if text is None else Edit(Span(at.stmt.lineno, 0, last_line(last) + 1, 0), text)


def settled(source: str, stmt: ast.If, answer: bool) -> Edit | None:
    at = written_at(source, stmt)
    if at is None or not isinstance(at.stmt, ast.If) or start(at.stmt.test) != start(stmt.test):
        return None
    branches = Branches(source_lines(source), at.stmt, len(at.block) == 1)
    text = branches.when_true() if answer else branches.when_false()
    return left_with(at, at.stmt.body if answer else at.stmt.orelse, text)


def handled(source: str, stmt: ast.Try) -> Edit | None:
    at = written_at(source, stmt)
    if at is None or not isinstance(at.stmt, ast.Try):
        return None
    taken = at.stmt.handlers[0].body
    return left_with(at, taken, Branches(source_lines(source), at.stmt, len(at.block) == 1).moved_out(taken))


def after_end(block: list[ast.stmt], runs: list[ast.stmt]) -> ast.stmt:
    held, *rest = block
    unseen = [n for s in rest for n in walk(s)]
    kept = has_yield(unseen) or any(bound_names(s) for s in rest)
    return held if not runs or kept or may_fall_off(runs) else [held, *rest][-1]


def shares_line(lines: list[str], stmt: ast.stmt) -> bool:
    line, col = end(stmt)
    before = lines[stmt.lineno - 1].encode()[: stmt.col_offset].strip()
    after = lines[line - 1].encode()[col:].strip()
    return bool(before) or (bool(after) and not after.startswith(b"#"))


def removed(source: str, stmt: ast.stmt) -> Edit:
    path = path_to(ast.parse(source), start(stmt))
    alone = not path or len(path[-1].block) == 1
    return replaced(stmt, "pass") if alone or shares_line(source_lines(source), stmt) else deleted_lines(stmt)


def without_condition(source: str, held: ast.comprehension, test: ast.expr) -> Edit | None:
    index = held.ifs.index(test)
    before = held.ifs[index - 1] if index else held.iter
    (line, first), (last, stop) = end(before), end(test)
    text = source_lines(source)[line - 1].encode()[first : test.col_offset]
    if line != last or test.lineno != line or text.split() != [b"if"]:
        return None
    return Edit(Span(line, first, line, stop, getattr(test, "file", None)), "")


def gives_value(func: ast.AST) -> bool:
    if not isinstance(func, ast.FunctionDef | ast.AsyncFunctionDef) or has_yield(own_nodes(func)):
        return False
    written = func.returns
    if written is not None:
        return not is_none(written.right if isinstance(written, ast.BinOp) else written)
    return any(isinstance(n, ast.Return) and n.value is not None for n in own_nodes(func))


def left_unset(func: ast.AST, match: ast.Match) -> bool:
    given = [bound_names(case) for case in match.cases if may_fall_off(case.body)]
    names = names_within(func)
    before = {n.id for n in names if isinstance(n.ctx, ast.Store) and start(n) < start(match)}
    known = before | bound_in(func)[1] | global_names(own_nodes(func))
    after = {n.id for n in names if isinstance(n.ctx, ast.Load) and start(n) >= end(match)}
    return bool(given) and bool(set.intersection(*given) & after - known)


def goes_on_after(source: str, subject: ast.expr) -> bool:
    tree = ast.parse(source)
    path = function_path(tree, start(subject)) or path_to(tree, start(subject))
    if not path or not isinstance(path[-1].stmt, ast.Match) or left_unset(path[0].parent, path[-1].stmt):
        return False
    loops = any(isinstance(step.parent, ast.While) and stops_while(step.parent) for step in path)
    ends = any(not may_fall_off(step.block[step.index + 1 :]) for step in path)
    return loops or ends or not gives_value(path[0].parent)
