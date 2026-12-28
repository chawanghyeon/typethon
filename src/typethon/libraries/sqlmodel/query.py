import ast
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Fix, error_at, help_only
from typethon.libraries.sqlmodel.tables import Column, Table
from typethon.syntax.calls import called_name, method_call
from typethon.syntax.expressions import compared_pair, impure, is_literal, is_none, name_attribute
from typethon.syntax.new_nodes import called, minus_one

COMPARES: dict[type[ast.cmpop], str] = {
    ast.Eq: "=",
    ast.NotEq: "!=",
    ast.Lt: "<",
    ast.LtE: "<=",
    ast.Gt: ">",
    ast.GtE: ">=",
}
REFLECTED: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Eq: ast.Eq,
    ast.NotEq: ast.NotEq,
    ast.Lt: ast.Gt,
    ast.LtE: ast.GtE,
    ast.Gt: ast.Lt,
    ast.GtE: ast.LtE,
}
NEGATED: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Lt: ast.GtE,
    ast.LtE: ast.Gt,
    ast.Gt: ast.LtE,
    ast.GtE: ast.Lt,
}
SAME: dict[type[ast.cmpop], str] = {ast.Eq: "{0} IS {1}", ast.NotEq: "{0} IS NOT {1} AND {0} IS NOT NULL"}
PATTERNS = {"like": "{0} LIKE ?", "startswith": "{0} LIKE ? || '%'", "endswith": "{0} LIKE '%' || ?"}
CHAINS = ("where", "filter", "order_by", "limit", "offset")
LOGICAL = {"and_": " AND ", "or_": " OR "}
LOGIC_FIX = help_only("write `(a) & (b)`, `(a) | (b)`, `and_(a, b)` or `or_(a, b)`")
NONE_FIX = help_only("compare with `None` as `Hero.age == None` or `Hero.age.is_(None)`")


@dataclass
class Query:
    cls: str
    sql: str
    params: list[ast.expr] = field(default_factory=list)


def refuse(node: ast.AST, message: str, fix: Fix | None = None) -> CompileError:
    return error_at(node, Code.UNSUPPORTED_SYNTAX, message, fix)


def unwound(e: ast.expr) -> tuple[ast.Call, list[ast.Call]] | None:
    calls: list[ast.Call] = []
    node = e
    while (step := method_call(node)) is not None:
        calls.append(step[0])
        node = step[1].value
    calls.reverse()
    return (node, calls) if isinstance(node, ast.Call) and called_name(node) == "select" else None


def one_argument(call: ast.Call) -> ast.expr:
    if len(call.args) != 1 or call.keywords:
        raise refuse(call, "this takes one value")
    return call.args[0]


class Compiler:
    def __init__(self, table: Table, classes: set[str], pure: bool) -> None:
        self.table = table
        self.classes = classes
        self.pure = pure
        self.params: list[ast.expr] = []
        self.where: list[str] = []
        self.order: list[str] = []
        self.paging: dict[str, ast.expr] = {}

    def column(self, e: ast.expr) -> Column | None:
        if isinstance(e, ast.Call) and called_name(e) == "col" and len(e.args) == 1:
            return self.column(e.args[0])
        attribute = name_attribute(e)
        if attribute is None:
            return None
        assert isinstance(attribute.value, ast.Name)
        if attribute.value.id != self.table.cls:
            if attribute.value.id in self.classes:
                raise refuse(e, "a query reads one table: joins and other tables' columns are not supported")
            return None
        found = self.table.column(attribute.attr)
        if found is None:
            raise refuse(e, f"`{self.table.cls}` has no column `{attribute.attr}`")
        return found

    def name(self, c: Column) -> str:
        return f"{self.table.sql}.{c.sql}"

    def param(self, e: ast.expr, c: Column | None = None) -> str:
        if self.pure and impure(e):
            raise refuse(e, "a query kept in a variable takes values without calls: build it where it is run")
        self.params.append(called("int", [e], e) if c is not None and c.kind == "bool" else e)
        return "?"

    def need_column(self, e: ast.expr) -> Column:
        found = self.column(e)
        if found is None:
            raise refuse(e, "this is not a column of the table: write `Hero.name`")
        return found

    def compare(self, e: ast.Compare, negate: bool) -> str:
        op = type(e.ops[0])
        if len(e.ops) != 1 or op not in COMPARES:
            raise refuse(e, "a condition compares one column with `==`, `!=`, `<`, `<=`, `>` or `>=`")
        left, right = compared_pair(e)
        if self.column(left) is None:
            left, right, op = right, left, REFLECTED[op]
        return self.against(self.need_column(left), NEGATED[op] if negate else op, right)

    def against(self, c: Column, op: type[ast.cmpop], right: ast.expr) -> str:
        other = self.column(right)
        if other is not None:
            return f"{self.name(c)} {COMPARES[op]} {self.name(other)}"
        if is_none(right) and op in (ast.Eq, ast.NotEq):
            return self.null_test(c, op is ast.Eq)
        if is_none(right):
            raise refuse(right, "`None` has no order in SQL", NONE_FIX)
        marked = self.param(right, c)
        if op in SAME and not is_literal(right):
            return SAME[op].format(self.name(c), marked)
        return f"{self.name(c)} {COMPARES[op]} {marked}"

    def null_test(self, c: Column, equal: bool) -> str:
        return f"{self.name(c)} IS {'' if equal else 'NOT '}NULL"

    def logical(self, parts: list[ast.expr], joiner: str, parent: str) -> str:
        text = joiner.join(self.condition(p, joiner) for p in parts)
        return f"({text})" if joiner == " OR " and parent == " AND " else text

    def condition(self, e: ast.expr, parent: str = " AND ") -> str:
        if isinstance(e, ast.Compare):
            return self.compare(e, False)
        if isinstance(e, ast.BinOp) and isinstance(e.op, ast.BitAnd | ast.BitOr):
            joiner = " AND " if isinstance(e.op, ast.BitAnd) else " OR "
            return self.logical([e.left, e.right], joiner, parent)
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Invert) and isinstance(e.operand, ast.Compare):
            return self.compare(e.operand, True)
        if isinstance(e, ast.Call) and called_name(e) in LOGICAL and e.args and not e.keywords:
            return self.logical(e.args, LOGICAL[called_name(e) or ""], parent)
        found = method_call(e)
        return self.bare(e) if found is None else self.method(*found)

    def bare(self, e: ast.expr) -> str:
        c = self.column(e)
        if c is not None and c.kind == "bool":
            return f"{self.name(c)} = 1"
        if isinstance(e, ast.BoolOp):
            raise refuse(e, "`and` and `or` cannot join conditions: Python gives them no meaning on columns", LOGIC_FIX)
        raise refuse(e, "this is not a condition typethon can write as SQL")

    def method(self, e: ast.Call, func: ast.Attribute) -> str:
        c = self.need_column(func.value)
        attr, args = func.attr, e.args
        if e.keywords:
            raise refuse(e, f"`{attr}` takes its values without keywords")
        if attr in PATTERNS and len(args) == 1:
            self.param(args[0])
            return PATTERNS[attr].format(self.name(c))
        if attr == "contains" and len(args) == 1:
            return f"{self.name(c)} LIKE '%' || {self.param(args[0])} || '%'"
        if attr in ("in_", "not_in") and len(args) == 1 and isinstance(args[0], ast.List | ast.Tuple):
            return self.membership(c, args[0], attr == "not_in")
        if attr in ("is_", "is_not") and len(args) == 1 and is_none(args[0]):
            return self.null_test(c, attr == "is_")
        if attr == "between" and len(args) == 2:
            return f"{self.name(c)} BETWEEN {self.param(args[0], c)} AND {self.param(args[1], c)}"
        raise refuse(e, f"`{attr}` is not supported in a query condition")

    def membership(self, c: Column, items: ast.List | ast.Tuple, negate: bool) -> str:
        if not items.elts or any(isinstance(i, ast.Starred) for i in items.elts):
            raise refuse(items, "`in_` takes a list written out with at least one value")
        marks = ", ".join(self.param(i, c) for i in items.elts)
        return f"{self.name(c)} {'NOT ' if negate else ''}IN ({marks})"

    def ordering(self, e: ast.expr) -> str:
        if isinstance(e, ast.Call) and called_name(e) in ("asc", "desc") and len(e.args) == 1:
            return f"{self.name(self.need_column(e.args[0]))} {(called_name(e) or '').upper()}"
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute) and e.func.attr in ("asc", "desc"):
            return f"{self.name(self.need_column(e.func.value))} {e.func.attr.upper()}"
        return self.name(self.need_column(e))

    def clause(self, call: ast.Call) -> None:
        attr = call.func.attr if isinstance(call.func, ast.Attribute) else ""
        if attr not in CHAINS:
            raise refuse(call, f"`{attr}` is not supported on a query: use where, order_by, offset and limit")
        if attr in ("where", "filter"):
            self.where += [self.condition(a) for a in call.args]
        elif attr == "order_by":
            self.order += [self.ordering(a) for a in call.args]
        elif attr in self.paging:
            raise refuse(call, f"`{attr}` is given twice")
        else:
            self.paging[attr] = one_argument(call)

    def paged(self, name: str) -> ast.expr | None:
        given = self.paging.get(name)
        return None if given is None or is_none(given) else given

    def text(self) -> str:
        names = ", ".join(self.name(c) for c in self.table.columns)
        sql = f"SELECT {names} FROM {self.table.sql}"
        sql += f" WHERE {' AND '.join(self.where)}" if self.where else ""
        sql += f" ORDER BY {', '.join(self.order)}" if self.order else ""
        offset, limit = self.paged("offset"), self.paged("limit")
        if limit is None and offset is not None:
            limit = minus_one(offset)
        if limit is not None:
            sql += " LIMIT ifnull(?, -1)" + (" OFFSET ifnull(?, 0)" if offset is not None else "")
            self.param(limit)
            if offset is not None:
                self.param(offset)
        return sql


def compile_query(e: ast.expr, tables: dict[str, Table], pure: bool) -> Query | None:
    chain = unwound(e)
    if chain is None:
        return None
    root, calls = chain
    table = tables.get(root.args[0].id) if len(root.args) == 1 and isinstance(root.args[0], ast.Name) else None
    if table is None or root.keywords:
        raise refuse(root, "`select` takes one table class, as `select(Hero)`: columns and joins are not supported")
    compiler = Compiler(table, set(tables), pure)
    for call in calls:
        compiler.clause(call)
    sql = compiler.text()
    return Query(table.cls, sql, compiler.params)
