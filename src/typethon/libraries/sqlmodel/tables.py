import ast
import re
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.syntax.annotation_parts import generic_name, subscripts, union_parts
from typethon.syntax.expressions import is_none

KINDS = ("int", "str", "float", "bool", "bytes")
SQL_TYPES = {"int": "INTEGER", "str": "VARCHAR", "float": "FLOAT", "bool": "BOOLEAN", "bytes": "BLOB"}
IDENTIFIER = re.compile(r"[a-z_][a-z0-9_]*\Z")
RESERVED = frozenset(
    "add after all alter analyse analyze and any array as asc asymmetric attach authorization autoincrement before"
    " begin"
    " between binary both by cascade case cast check collate column commit conflict constraint create cross"
    " current_date current_role current_time current_timestamp current_user database default deferrable deferred"
    " delete desc detach distinct do drop each else end escape except exclusive exists explain fail false for foreign"
    " freeze from full glob grant group having if ignore ilike immediate in index indexed initially inner insert"
    " instead intersect into is isnull join key leading left like limit localtime localtimestamp match natural new"
    " not notnull null of off offset old on only or order outer overlaps placing plan pragma primary query raise"
    " references reindex rename replace restrict right rollback row select session_user set similar some symmetric"
    " table temp temporary then to trailing transaction trigger true union unique update user using vacuum values"
    " verbose view virtual when where".split()
)
NAME_FIX = help_only("use a lowercase name of letters, digits and `_` that is not an SQL keyword")


@dataclass
class SqlField:
    name: str
    annotation: ast.expr
    primary: bool = False
    index: bool = False
    unique: bool = False
    reference: str | None = None
    constrained: bool = False


@dataclass
class Column:
    name: str
    kind: str
    nullable: bool
    primary: bool
    index: bool
    unique: bool
    reference: str | None
    optional: bool

    @property
    def read_type(self) -> str:
        base = "int" if self.kind == "bool" else self.kind
        return f"{base} | None" if self.nullable else base


@dataclass
class Table:
    cls: str
    name: str
    columns: list[Column]
    node: ast.ClassDef

    @property
    def key(self) -> Column:
        return next(c for c in self.columns if c.primary)

    def column(self, name: str) -> Column | None:
        return next((c for c in self.columns if c.name == name), None)


def function_name(cls: str, what: str) -> str:
    return f"$sql_{cls}_{what}"


def nullable(found: tuple[str, bool] | None) -> tuple[str, bool] | None:
    return (found[0], True) if found is not None and not found[1] else None


def column_kind(annotation: ast.expr) -> tuple[str, bool] | None:
    parts = union_parts(annotation)
    if parts is not None and len(parts) == 2 and (is_none(parts[0]) or is_none(parts[1])):
        inner = parts[1] if is_none(parts[0]) else parts[0]
        return nullable(column_kind(inner))
    if isinstance(annotation, ast.Subscript) and generic_name(annotation) == "Optional":
        return nullable(column_kind(subscripts(annotation)[0]))
    if isinstance(annotation, ast.Name) and annotation.id in KINDS:
        return annotation.id, False
    return None


def checked_name(node: ast.AST, name: str, what: str) -> None:
    if IDENTIFIER.match(name) is None or name in RESERVED:
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, f"{what} `{name}` would need quoting in SQL", NAME_FIX)


def column_of(f: SqlField) -> Column:
    found = column_kind(f.annotation)
    if found is None:
        message = f"`{f.name}` has a type that is not a column: use int, str, float, bool or bytes, or `| None`"
        raise error_at(f.annotation, Code.INVALID_TYPE_FORM, message)
    kind, optional = found
    checked_name(f.annotation, f.name, "the column")
    if f.primary and (kind not in ("int", "str") or (optional and kind != "int")):
        raise error_at(f.annotation, Code.INVALID_TYPE_FORM, "a primary key is an `int`, `int | None` or `str`")
    if kind == "bool" and optional:
        raise error_at(f.annotation, Code.INVALID_TYPE_FORM, "`bool | None` has no column: SQLite stores 0, 1 or NULL")
    return Column(f.name, kind, optional and not f.primary, f.primary, f.index, f.unique, f.reference, optional)


def build_table(node: ast.ClassDef, name: str, fields: list[SqlField]) -> Table:
    checked_name(node, name, "the table")
    columns = [column_of(f) for f in fields]
    if sum(c.primary for c in columns) != 1:
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, "a table has exactly one `Field(primary_key=True)`")
    return Table(node.name, name, columns, node)


def reference_of(table: Table, column: Column, tables: dict[str, Table]) -> Table:
    target, _, key = (column.reference or "").partition(".")
    found = next((t for t in tables.values() if t.name == target), None)
    if found is None or found.key.name != key or found.key.kind != column.kind:
        message = f"`foreign_key={column.reference!r}` names no primary key of a table with the type of `{column.name}`"
        raise error_at(table.node, Code.INVALID_CLASS_DEFINITION, message)
    return found


def ordered(tables: dict[str, Table]) -> list[Table]:
    done: list[Table] = []
    waiting = sorted(tables.values(), key=lambda t: t.name)
    while waiting:
        ready = [t for t in waiting if all(r in done or r is t for r in references(t, tables))]
        if not ready:
            raise error_at(waiting[0].node, Code.INVALID_CLASS_DEFINITION, "tables refer to each other in a cycle")
        done.append(ready[0])
        waiting.remove(ready[0])
    return done


def references(table: Table, tables: dict[str, Table]) -> list[Table]:
    return [reference_of(table, c, tables) for c in table.columns if c.reference is not None]


def table_ddl(table: Table, tables: dict[str, Table]) -> str:
    lines = [f"{c.name} {SQL_TYPES[c.kind]}" + ("" if c.nullable else " NOT NULL") for c in table.columns]
    lines.append(f"PRIMARY KEY ({table.key.name})")
    lines += [f"UNIQUE ({c.name})" for c in table.columns if c.unique and not c.index]
    for c in table.columns:
        if c.reference is not None:
            target = reference_of(table, c, tables)
            lines.append(f"FOREIGN KEY({c.name}) REFERENCES {target.name} ({target.key.name})")
    return f"CREATE TABLE IF NOT EXISTS {table.name} ({', '.join(lines)})"


def index_ddl(table: Table) -> list[str]:
    made = []
    for c in table.columns:
        if c.index:
            unique = "UNIQUE " if c.unique else ""
            made.append(f"CREATE {unique}INDEX IF NOT EXISTS ix_{table.name}_{c.name} ON {table.name} ({c.name})")
    return made
