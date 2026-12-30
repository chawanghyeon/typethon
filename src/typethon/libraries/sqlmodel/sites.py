import ast
from collections import Counter

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only
from typethon.libraries.sqlmodel.changes import TERMINALS, Context, Scope, check_changes, session_call, terminal_of
from typethon.libraries.sqlmodel.query import compile_query, kept_query, queried_table
from typethon.libraries.sqlmodel.tables import function_name
from typethon.syntax.annotation_parts import type_names
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name, sole_argument
from typethon.syntax.expressions import named, string_literal
from typethon.syntax.names import is_store, read_names
from typethon.syntax.new_nodes import assigning, called, called_method, loaded
from typethon.syntax.scopes import own_parameters
from typethon.syntax.statements import assigned_name, assigned_value
from typethon.syntax.walk import Transformer, copied, own_nodes, visit_items

STATEMENTS = ("add", "delete", "refresh", "add_all")
SESSION_METHODS = ("commit", "rollback", "close", "flush", "get", "exec", *STATEMENTS)
DDL_CALLS = ("create_all", "drop_all")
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


def refuse(node: ast.AST, message: str) -> CompileError:
    return error_at(node, Code.UNSUPPORTED_SYNTAX, message)


def session_aliases(tree: ast.Module) -> set[str]:
    found = {"Session"}
    for node in tree.body:
        name, value = assigned_name(node), assigned_value(node)
        if name is not None and value is not None and "Session" in read_names(value):
            found.add(name)
    return found


def bind_sessions(n: ast.AST, scope: Scope) -> None:
    value, name = assigned_value(n), assigned_name(n)
    if value is not None and called_name(value) == "Session" and name is not None:
        scope.sessions.add(name)
    if isinstance(n, ast.With | ast.AsyncWith):
        for item in n.items:
            if called_name(item.context_expr) == "Session" and isinstance(item.optional_vars, ast.Name):
                scope.sessions.add(item.optional_vars.id)


def bind_queries(ctx: Context, nodes: list[ast.AST], scope: Scope, bound: Counter[str]) -> None:
    given: list[tuple[str, ast.expr]] = []
    for n in nodes:
        name, value = assigned_name(n), assigned_value(n)
        if name is not None and value is not None:
            given.append((name, value))
            if session_call(value, scope, "exec") is not None:
                scope.results.add(name)
    known = -1
    while known < len(scope.queries):
        known = len(scope.queries)
        for name, value in given:
            table = queried_table(value, scope.queries, ctx.tables)
            if table is not None:
                scope.queries.setdefault(name, table)
    for name, table in scope.queries.items():
        same = [v for n, v in given if n == name and queried_table(v, scope.queries, ctx.tables) is table]
        if len(same) != bound[name]:
            raise refuse(same[0], f"`{name}` is also given something that is no query of `{table.cls}`: use two names")


def scope_for(ctx: Context, args: list[ast.arg], body: list[ast.stmt], parent: Scope | None) -> Scope:
    scope = Scope(sessions=set(parent.sessions) if parent else set())
    for a in args:
        names = type_names(a.annotation)
        if names & ctx.aliases:
            scope.sessions.add(a.arg)
        if names & ctx.classes:
            scope.models.add(a.arg)
        if names & ctx.tables.keys():
            scope.lent.add(a.arg)
    nodes = own_nodes(ast.Module(body, []))
    bound = Counter(n.id for n in nodes if is_store(n))
    bound.update(a.arg for a in args)
    for n in nodes:
        bind_sessions(n, scope)
    bind_queries(ctx, nodes, scope, bound)
    return scope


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
        visit_items(tree, self, self.errors)

    def function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.AST:
        with self.errors.within(node):
            scope = scope_for(self.ctx, own_parameters(node.args), node.body, self.scopes[-1] if self.scopes else None)
            check_changes(self.ctx, scope, node.body)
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
        chained = {id(n.value) for n in nodes if isinstance(n, ast.Attribute) and n.attr.startswith("$")}
        for n in nodes:
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in scope.queries:
                if id(n) not in chained:
                    raise refuse(n, f"the query `{n.id}` is only extended or handed to `session.exec`")
        yields = [n.value for n in nodes if isinstance(n, ast.Yield)]
        if node.returns is None and any(isinstance(y, ast.Name) and y.id in scope.sessions for y in yields):
            node.returns = placed(ast.Subscript(loaded("Iterator", node), loaded("Session", node), ast.Load()), node)
            self.iterators = True

    def query(self, e: ast.expr) -> ast.expr | None:
        table = queried_table(e, self.scope.queries, self.ctx.tables)
        return None if table is None else kept_query(self.visit(e), table, self.ctx.tables)

    def visit_Assign(self, node: ast.Assign | ast.AnnAssign) -> ast.AST:
        name = assigned_name(node)
        if name not in self.scope.queries or node.value is None:
            return self.generic_visit(node)
        made = self.query(node.value)
        assert name is not None and made is not None
        return assigning(name, made, node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AST:
        return self.visit_Assign(node)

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
        return self.unchecked(node)

    def unchecked(self, node: ast.Call) -> ast.expr:
        table = self.ctx.tables.get(node.func.id) if isinstance(node.func, ast.Name) else None
        if table is None or not table.validated:
            return node
        if any(kw.arg is None for kw in node.keywords):
            message = f"SQLModel runs no validator where `{table.cls}` is called, so `**` stores unread values"
            fix = help_only(f"write `{table.cls}.model_validate(...)`, which runs them, or name each field")
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, fix)
        node.func = placed(ast.Attribute(node.func, "model_construct", ast.Load()), node.func)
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
        arg, func = call.args[0], call.func
        assert isinstance(func, ast.Attribute)
        conn = placed(ast.Attribute(func.value, "$conn", ast.Load()), at)
        table = queried_table(arg, self.scope.queries, self.ctx.tables)
        if table is None:
            raise refuse(arg, "`session.exec` takes `select(...)` or a name that was given one")
        query = compile_query(arg, self.ctx.tables)
        if query is None:
            made = kept_query(self.visit(arg), table, self.ctx.tables)
            return called(function_name(table.cls, what), [called_method(made, "$run", [conn], at)], at)
        args: list[ast.expr] = [placed(ast.Constant(query.sql), at)]
        if query.params:
            args.append(placed(ast.Tuple([self.visit(p) for p in query.params], ast.Load()), at))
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
        if not named(func.value, self.ctx.classes):
            return None
        table = self.ctx.tables.get(func.value.id)
        if func.attr == "model_validate_json" and table is not None and table.validated:
            message = (
                f"SQLModel runs no check where `model_validate_json` of the table class `{table.cls}` reads a text"
            )
            fix = help_only(f"write `{table.cls}.model_validate(json.loads(text))`, which runs them")
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, fix)
        if func.attr != "model_validate":
            return None
        arg = sole_argument(node)
        if not named(arg, self.scope.models):
            return None
        node.args = [called_method(arg, "model_dump", [], node)]
        return node
