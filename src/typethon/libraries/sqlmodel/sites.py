import ast
from collections import Counter
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only
from typethon.libraries.sqlmodel.query import Query, compile_query
from typethon.libraries.sqlmodel.tables import Table, function_name
from typethon.syntax.annotation_parts import type_names
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name, called_on, sole_argument
from typethon.syntax.expressions import is_literal, listed_items, named, string_literal
from typethon.syntax.names import is_store, plain_names
from typethon.syntax.new_nodes import assigning, called, called_method, loaded
from typethon.syntax.scopes import own_parameters
from typethon.syntax.statements import assigned_name, assigned_target, assigned_value
from typethon.syntax.walk import Transformer, copied, own_nodes, visit_items, walk

STATEMENTS = ("add", "delete", "refresh", "add_all")
SESSION_METHODS = ("commit", "rollback", "close", "flush", "get", "exec", *STATEMENTS)
PICKS = ("first", "one", "one_or_none")
DDL_CALLS = ("create_all", "drop_all")
TERMINALS = ("all", *PICKS)
ECHO = "`echo=True` prints SQL through `logging` with timestamps, which typethon does not reproduce"
URL = "typethon opens `sqlite:///FILE` urls: a file path, not `sqlite://` or `sqlite:///:memory:`"
DATABASES = {
    "postgresql": "PostgreSQL",
    "postgres": "PostgreSQL",
    "mysql": "MySQL",
    "mariadb": "MariaDB",
    "oracle": "Oracle",
    "mssql": "SQL Server",
}
ADD_FIX = help_only("call `session.add(hero)` for each object you change: typethon writes only what is added")


@dataclass
class Context:
    tables: dict[str, Table]
    classes: set[str]
    aliases: set[str]


@dataclass
class Scope:
    sessions: set[str] = field(default_factory=set)
    queries: dict[str, Query] = field(default_factory=dict)
    results: set[str] = field(default_factory=set)
    models: set[str] = field(default_factory=set)
    dropped: dict[int, list[ast.stmt]] = field(default_factory=dict)


def refuse(node: ast.AST, message: str) -> CompileError:
    return error_at(node, Code.UNSUPPORTED_SYNTAX, message)


def session_aliases(tree: ast.Module) -> set[str]:
    found = {"Session"}
    for node in tree.body:
        name, value = assigned_name(node), assigned_value(node)
        if name is not None and value is not None and "Session" in type_names(value):
            found.add(name)
    return found


def session_call(e: ast.AST | None, scope: Scope, attr: str) -> ast.Call | None:
    receiver = called_on(e, attr) if e is not None else None
    return e if isinstance(e, ast.Call) and named(receiver, scope.sessions) else None


def terminal_of(e: ast.AST, scope: Scope) -> tuple[ast.Call, str] | None:
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute) and e.func.attr in TERMINALS:
        inner = session_call(e.func.value, scope, "exec")
        return (inner, e.func.attr) if inner is not None else None
    return None


def bind_sessions(n: ast.AST, scope: Scope) -> None:
    value, name = assigned_value(n), assigned_name(n)
    if value is not None and called_name(value) == "Session" and name is not None:
        scope.sessions.add(name)
    if isinstance(n, ast.With | ast.AsyncWith):
        for item in n.items:
            if called_name(item.context_expr) == "Session" and isinstance(item.optional_vars, ast.Name):
                scope.sessions.add(item.optional_vars.id)


def held_params(query: Query, name: str) -> list[ast.stmt]:
    held: list[ast.stmt] = []
    for i, param in enumerate(query.params):
        if not isinstance(param, ast.Name) and not is_literal(param):
            kept = f"$sql_param_{name}_{i}"
            held.append(assigning(kept, param, param))
            query.params[i] = loaded(kept, param)
    return held


def bind_queries(ctx: Context, n: ast.AST, scope: Scope, bound: Counter[str]) -> None:
    if not isinstance(n, ast.Assign | ast.AnnAssign) or n.value is None:
        return
    target = assigned_target(n)
    if not isinstance(target, ast.Name):
        return
    if session_call(n.value, scope, "exec") is not None:
        scope.results.add(target.id)
        return
    query = compile_query(n.value, ctx.tables, True)
    if query is None:
        return
    names = [p.id for e in query.params for p in walk(e) if isinstance(p, ast.Name)]
    if bound[target.id] != 1 or any(bound[name] > 1 for name in names):
        raise refuse(n, "a query kept in a variable, and the names it reads, are assigned once")
    scope.queries[target.id] = query
    scope.dropped[id(n)] = held_params(query, target.id)


def scope_for(ctx: Context, args: list[ast.arg], body: list[ast.stmt], parent: Scope | None) -> Scope:
    scope = Scope(sessions=set(parent.sessions) if parent else set())
    for a in args:
        names = type_names(a.annotation)
        if names & ctx.aliases:
            scope.sessions.add(a.arg)
        if names & ctx.classes:
            scope.models.add(a.arg)
    nodes = own_nodes(ast.Module(body, []))
    bound = Counter(n.id for n in nodes if is_store(n))
    bound.update(a.arg for a in args)
    for n in nodes:
        bind_sessions(n, scope)
    for n in nodes:
        bind_queries(ctx, n, scope, bound)
    return scope


def fetch_kind(e: ast.expr | None, scope: Scope) -> str | None:
    if session_call(e, scope, "get") is not None:
        return "one"
    found = terminal_of(e, scope) if e is not None else None
    if found is not None:
        return "many" if found[1] == "all" else "one"
    return "many" if session_call(e, scope, "exec") is not None else None


def fetched_in(body: list[ast.stmt], scope: Scope) -> set[str]:
    names: set[str] = set()
    lists = set(scope.results)
    for n in own_nodes(ast.Module(body, [])):
        name = assigned_name(n)
        if name is not None:
            kind = fetch_kind(assigned_value(n), scope)
            if kind == "one":
                names.add(name)
            elif kind == "many":
                lists.add(name)
        elif isinstance(n, ast.For) and isinstance(n.target, ast.Name):
            if fetch_kind(n.iter, scope) == "many" or (isinstance(n.iter, ast.Name) and n.iter.id in lists):
                names.add(n.target.id)
    return names


def changed_names(n: ast.AST, fetched: set[str]) -> str | None:
    stored = [n.target] if isinstance(n, ast.AugAssign) else n.targets if isinstance(n, ast.Assign) else []
    for t in stored:
        if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id in fetched:
            return t.value.id
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "sqlmodel_update":
        if isinstance(n.func.value, ast.Name) and n.func.value.id in fetched:
            return n.func.value.id
    return None


def handed_over(n: ast.AST, scope: Scope) -> list[str]:
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name):
        if n.func.value.id in scope.sessions and n.func.attr in ("add", "delete", "add_all") and n.args:
            return plain_names(listed_items(n.args[0]))
    return []


def check_dirty(body: list[ast.stmt], scope: Scope) -> None:
    fetched = fetched_in(body, scope)
    if not fetched:
        return
    nodes = own_nodes(ast.Module(body, []))
    given = {name for n in nodes for name in handed_over(n, scope)}
    for n in nodes:
        name = changed_names(n, fetched)
        if name is not None and name not in given:
            raise error_at(n, Code.INVALID_CALL, f"`{name}` is changed but never given to `session.add`", ADD_FIX)


def leading_text(url: ast.expr) -> str:
    first = url.values[0] if isinstance(url, ast.JoinedStr) and url.values else url
    return string_literal(first) or ""


def check_url(url: ast.expr) -> None:
    scheme, found, _ = leading_text(url).partition("://")
    kind = scheme.partition("+")[0]
    if found and kind != "sqlite":
        name = DATABASES.get(kind, f"`{kind}`")
        fix = help_only(f'write `create_engine("sqlite:///app.db")`, or keep the code that asks {name} in Python')
        message = f"typethon opens SQLite files only, and this url asks for {name}"
        raise error_at(url, Code.UNSUPPORTED_SYNTAX, message, fix)
    text = string_literal(url)
    if text is not None and (not text.startswith("sqlite:///") or text in ("sqlite:///", "sqlite:///:memory:")):
        raise refuse(url, URL)


def engine_call(node: ast.Call) -> ast.Call:
    urls = [*node.args, *(kw.value for kw in node.keywords if kw.arg == "url")]
    if len(urls) != 1 or len(node.args) > 1:
        raise refuse(node, "`create_engine` takes the url first, as `create_engine(url)`")
    for kw in node.keywords:
        if kw.arg == "echo" and not (isinstance(kw.value, ast.Constant) and kw.value.value is False):
            raise refuse(kw.value, ECHO)
        if kw.arg not in ("url", "echo", "connect_args"):
            raise refuse(kw.value, f"`create_engine` takes no `{kw.arg}`: only the url, `echo=False`, `connect_args`")
    check_url(urls[0])
    return called("SqlEngine", urls, node)


class Sites(Transformer):
    def __init__(self, ctx: Context, errors: Diagnostics) -> None:
        self.ctx = ctx
        self.errors = errors
        self.scopes: list[Scope] = []
        self.made = 0
        self.iterators = False

    @property
    def scope(self) -> Scope:
        return self.scopes[-1]

    def lower(self, tree: ast.Module) -> None:
        self.scopes.append(scope_for(self.ctx, [], tree.body, None))
        visit_items(tree, self.visit, self.errors)

    def function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.AST:
        with self.errors.within(node):
            scope = scope_for(self.ctx, own_parameters(node.args), node.body, self.scopes[-1] if self.scopes else None)
            check_dirty(node.body, scope)
            self.scopes.append(scope)
            try:
                self.generic_visit(node)
                self.finished(node, scope)
            finally:
                self.scopes.pop()
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        return self.function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        return self.function(node)

    def finished(self, node: ast.FunctionDef | ast.AsyncFunctionDef, scope: Scope) -> None:
        nodes = own_nodes(ast.Module(node.body, []))
        for n in nodes:
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in scope.queries:
                raise refuse(n, f"the query `{n.id}` is only handed to `session.exec`")
        yields = [n.value for n in nodes if isinstance(n, ast.Yield)]
        if node.returns is None and any(isinstance(y, ast.Name) and y.id in scope.sessions for y in yields):
            node.returns = placed(ast.Subscript(loaded("Iterator", node), loaded("Session", node), ast.Load()), node)
            self.iterators = True

    def dropped(self, node: ast.stmt) -> list[ast.stmt] | None:
        held = self.scope.dropped.get(id(node))
        return None if held is None else [self.visit(s) for s in held] or [placed(ast.Pass(), node)]

    def visit_Assign(self, node: ast.Assign) -> ast.AST | list[ast.stmt]:
        return self.dropped(node) or self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AST | list[ast.stmt]:
        return self.dropped(node) or self.generic_visit(node)

    def visit_With(self, node: ast.With) -> ast.AST | list[ast.stmt]:
        item = node.items[0]
        if called_name(item.context_expr) != "Session":
            return self.generic_visit(node)
        name = item.optional_vars
        if len(node.items) != 1 or not isinstance(name, ast.Name):
            raise refuse(node, "a session is opened as `with Session(engine) as session:`")
        target = placed(ast.Name(name.id, ast.Store()), name)
        opened = placed(ast.Assign([target], item.context_expr), node)
        closing = placed(ast.Expr(called_method(loaded(name.id, name), "close", [], node)), node)
        guarded = placed(ast.Try(node.body, [], [], [closing]), node)
        return [self.visit(opened), self.visit(guarded)]

    def visit_Expr(self, node: ast.Expr) -> ast.AST | list[ast.stmt]:
        call = node.value
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr in STATEMENTS:
            if isinstance(call.func.value, ast.Name) and call.func.value.id in self.scope.sessions:
                return self.statements(node, call, call.func)
        return self.generic_visit(node)

    def temporary(self, value: ast.expr, out: list[ast.stmt]) -> ast.expr:
        if isinstance(value, ast.Name):
            return value
        self.made += 1
        name = f"$sql_value_{self.made}"
        out.append(assigning(name, value, value))
        return loaded(name, value)

    def statements(self, node: ast.Expr, call: ast.Call, func: ast.Attribute) -> list[ast.stmt]:
        session = func.value
        if len(call.args) != 1 or call.keywords:
            raise refuse(call, f"`session.{func.attr}` takes one value")
        arg = self.visit(call.args[0])
        if func.attr == "add_all" and not isinstance(arg, ast.List | ast.Tuple):
            raise refuse(call, "`add_all` takes a list written out, as `session.add_all([a, b])`")
        items = list(arg.elts) if func.attr == "add_all" and isinstance(arg, ast.List | ast.Tuple) else [arg]
        out: list[ast.stmt] = []
        for item in items:
            target = self.temporary(item, out)
            if func.attr == "refresh" and target is not item:
                raise refuse(call, "`refresh` takes a variable")
            method = called_method(target, "$sql_" + ("add" if func.attr == "add_all" else func.attr), [], node)
            method.args = [copied(session)]
            out.append(placed(ast.Expr(method), node))
        return out

    def visit_Call(self, node: ast.Call) -> ast.expr:
        made = self.rewritten(node)
        if made is not None:
            return made
        self.generic_visit(node)
        return node

    def rewritten(self, node: ast.Call) -> ast.expr | None:
        func = node.func
        if called_name(node) == "create_engine":
            return engine_call(node)
        if not isinstance(func, ast.Attribute):
            return None
        found = terminal_of(node, self.scope)
        if found is not None:
            return self.pick(node, *found)
        if isinstance(func.value, ast.Name) and func.value.id in self.scope.results and func.attr in TERMINALS:
            return self.listed(node, func)
        if isinstance(func.value, ast.Name) and func.value.id in self.scope.sessions:
            return self.on_session(node, func)
        return self.metadata(node, func) or self.validated(node, func)

    def listed(self, node: ast.Call, func: ast.Attribute) -> ast.expr:
        if func.attr != "all" or node.args or node.keywords:
            raise refuse(node, "a result kept in a variable gives `all()`: write `session.exec(query).first()`")
        return func.value

    def pick(self, node: ast.Call, inner: ast.Call, attr: str) -> ast.expr:
        if node.args or node.keywords:
            raise refuse(node, f"`{attr}` takes no value")
        return self.run(inner, "rows" if attr == "all" else attr, node)

    def on_session(self, node: ast.Call, func: ast.Attribute) -> ast.expr | None:
        if func.attr not in SESSION_METHODS:
            raise refuse(node, f"`session.{func.attr}` is not supported: use get, exec, add, delete, refresh, commit")
        if func.attr in STATEMENTS:
            raise refuse(node, f"`session.{func.attr}(...)` is a statement of its own, not a value")
        if func.attr == "exec":
            return self.run(node, "rows", node)
        if func.attr == "get":
            return self.get(node, func)
        return None

    def get(self, node: ast.Call, func: ast.Attribute) -> ast.expr:
        table = node.args[0] if len(node.args) == 2 and isinstance(node.args[0], ast.Name) else None
        if table is None or table.id not in self.ctx.tables or node.keywords:
            raise refuse(node, "`session.get` takes a table class and a key, as `session.get(Hero, 1)`")
        return called(function_name(table.id, "get"), [func.value, self.visit(node.args[1])], node)

    def run(self, call: ast.Call, what: str, at: ast.AST) -> ast.expr:
        if len(call.args) != 1 or call.keywords:
            raise refuse(call, "`session.exec` takes one query")
        arg = call.args[0]
        if isinstance(arg, ast.Name) and arg.id in self.scope.queries:
            query = copied(self.scope.queries[arg.id])
        else:
            query = compile_query(arg, self.ctx.tables, False)
        if query is None:
            raise refuse(arg, "`session.exec` takes `select(...)` or a name that was given one")
        func = call.func
        assert isinstance(func, ast.Attribute)
        args: list[ast.expr] = [placed(ast.Constant(query.sql), at)]
        if query.params:
            args.append(placed(ast.Tuple([self.visit(p) for p in query.params], ast.Load()), at))
        conn = placed(ast.Attribute(func.value, "$conn", ast.Load()), at)
        return called(function_name(query.cls, what), [called_method(conn, "execute", args, at)], at)

    def metadata(self, node: ast.Call, func: ast.Attribute) -> ast.expr | None:
        owner = func.value
        if not (isinstance(owner, ast.Attribute) and owner.attr == "metadata" and func.attr in DDL_CALLS):
            return None
        if not (isinstance(owner.value, ast.Name) and owner.value.id == "SQLModel"):
            return None
        if len(node.args) != 1 or node.keywords:
            raise refuse(node, f"`metadata.{func.attr}` takes the engine, as `SQLModel.metadata.create_all(engine)`")
        return called("$sql_" + func.attr, node.args, node)

    def validated(self, node: ast.Call, func: ast.Attribute) -> ast.expr | None:
        if func.attr != "model_validate" or not (
            isinstance(func.value, ast.Name) and func.value.id in self.ctx.classes
        ):
            return None
        arg = sole_argument(node)
        if not named(arg, self.scope.models):
            return None
        node.args = [called_method(arg, "model_dump", [], node)]
        return node
