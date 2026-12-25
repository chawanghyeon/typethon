import ast

from typethon.libraries.http.prelude import render
from typethon.middle.library import Otherwise, Picked, Variant
from typethon.middle.types import BYTES, STR, OptT, TupleT, Type, UnionT
from typethon.syntax.astutil import placed
from typethon.syntax.calls import is_method, keyword_values
from typethon.syntax.expressions import dotted_name, is_none, named, string_literal
from typethon.syntax.names import read_outside, typed_names
from typethon.syntax.new_nodes import called, called_method
from typethon.syntax.statements import assigned_name, assigned_target, assigned_value
from typethon.syntax.walk import Transformer, copied, walk

PARTS, ITEM, CONTENT = "$http_parts", "$http_item", "$http_content"
OPENED, BASENAME, FILE = "$http_opened", "$http_base", "$http_file"
FILES, NAMELESS = "files", "\0"
TAKEN = {FILES: (PARTS, f"{PARTS}__mapping", f"{PARTS}__maybe")}
SHOWN = dict.fromkeys((*TAKEN[FILES], ITEM, CONTENT, FILE), FILES)
EITHER = UnionT((BYTES, STR))
CONTENTS: dict[str, Type] = {"bytes": BYTES, "text": STR, "either": EITHER}
FILE_NAMES: dict[str, Type] = {"named": STR, "maybe": OptT(STR)}
WRITTEN: dict[Type, str] = {STR: "str", BYTES: "bytes", EITHER: "bytes | str", OptT(STR): "str | None"}
SHAPES = {
    f"{name}_{held}{kind}": (file, content, *([STR] if kind else []))
    for name, file in FILE_NAMES.items()
    for held, content in CONTENTS.items()
    for kind in ("", "_typed")
}
ITEMS: dict[str, Type] = {**CONTENTS, **{name: TupleT(shape) for name, shape in SHAPES.items()}}
VARIANTS: dict[str, tuple[Variant, ...]] = {
    owner: tuple(Variant(f"{owner}_{name}", 0, "value", Picked.TYPE, (t,)) for name, t in types.items())
    for owner, types in ((ITEM, ITEMS), (CONTENT, CONTENTS))
}
WANTS = "a file to send is `bytes`, a text, an open file or a `BytesIO`"
OTHERWISE = {
    ITEM: Otherwise(("BytesIO",), WANTS, "give its name too: `files={'file': ('name.txt', content)}`"),
    CONTENT: Otherwise(("BytesIO", "BinaryIO"), WANTS, "give what it holds as `bytes`"),
}
DEFINED = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
Display = ast.Dict | ast.List | ast.DictComp | ast.ListComp
PURE_CALLS = ("os.path.join", "os.path.abspath", "os.path.expanduser", "Path", "str")
PAIR = 2
SIZES = (2, 3)


def is_pure(e: ast.expr) -> bool:
    calls = [n for n in walk(e) if isinstance(n, ast.Call | ast.Await | ast.NamedExpr)]
    return all(isinstance(n, ast.Call) and dotted_name(n.func) in PURE_CALLS for n in calls)


def opened_path(e: ast.expr | None) -> ast.expr | None:
    if not isinstance(e, ast.Call):
        return None
    method = isinstance(e.func, ast.Attribute) and e.func.attr == "open"
    if not method and not (named(e.func, ("open",)) and e.args):
        return None
    mode = [*(e.args if method else e.args[1:]), *keyword_values(e).values()]
    if len(mode) != 1 or string_literal(mode[0]) != "rb":
        return None
    return e.func.value if isinstance(e.func, ast.Attribute) else e.args[0]


def opened_names(nodes: list[ast.AST]) -> dict[str, ast.expr]:
    given = [(n.optional_vars, n.context_expr) for n in nodes if isinstance(n, ast.withitem)]
    given += [(assigned_target(n), n.value) for n in nodes if isinstance(n, ast.Assign)]
    paths = [(target.id, opened_path(value)) for target, value in given if isinstance(target, ast.Name)]
    return {name: path for name, path in paths if path is not None and is_pure(path)}


def filled(n: ast.AST) -> ast.expr | None:
    if isinstance(n, ast.Call) and is_method(n, "append") and isinstance(n.func, ast.Attribute) and len(n.args) == 1:
        return n.func.value
    target = assigned_target(n) if isinstance(n, ast.Assign) else None
    return target.value if isinstance(target, ast.Subscript) else None


def only_sent(nodes: list[ast.AST], given: list[ast.expr]) -> set[str]:
    places = [*given, *(place for n in nodes if (place := filled(n)) is not None)]
    places += [n.test for n in nodes if isinstance(n, ast.If | ast.IfExp)]
    return {e.id for e in given if isinstance(e, ast.Name)} - read_outside(nodes, places) - typed_names(nodes)


class Uploads(Transformer):
    def __init__(self, nodes: list[ast.AST]) -> None:
        self.opened = opened_names(nodes)
        given = [value for n in nodes if isinstance(n, ast.Call) and (value := keyword_values(n).get(FILES))]
        self.kept = only_sent(nodes, given)
        held = [value for n in nodes if (value := assigned_value(n)) and assigned_name(n) in self.kept]
        self.displays = [e for e in (*given, *held) if isinstance(e, Display)]

    def content(self, e: ast.expr) -> ast.expr:
        if isinstance(e, ast.Constant) and isinstance(e.value, str):
            return placed(ast.Constant(e.value.encode()), e)
        path = opened_path(e)
        if path is not None:
            return placed(ast.Subscript(called(OPENED, [text_of(path)], e), placed(ast.Constant(1), e), ast.Load()), e)
        return called_method(e, "read", [], e) if named(e, self.opened) else called(CONTENT, [e], e)

    def sent(self, e: ast.expr) -> ast.expr:
        path = opened_path(e)
        if path is not None:
            return called(OPENED, [text_of(path)], e)
        if named(e, self.opened):
            name: ast.expr = called(BASENAME, [text_of(copied(self.opened[e.id]))], e)
            return self.item([name, e], e)
        if isinstance(e, ast.Tuple) and len(e.elts) in SIZES:
            return self.item(e.elts, e)
        return called(ITEM, [e], e)

    def item(self, parts: list[ast.expr], at: ast.expr) -> ast.expr:
        name = placed(ast.Constant(NAMELESS), at) if is_none(parts[0]) else parts[0]
        if string_literal(name) is None:
            name = called(FILE, [name], name)
        kind = parts[2:] or [placed(ast.Constant(""), at)]
        return placed(ast.Tuple([name, self.content(parts[1]), *kind], ast.Load()), at)

    def pair(self, e: ast.expr) -> None:
        if isinstance(e, ast.Tuple) and len(e.elts) == PAIR:
            e.elts[1] = self.sent(e.elts[1])

    def visit_Dict(self, node: ast.Dict) -> ast.Dict:
        self.generic_visit(node)
        if node in self.displays:
            node.values = [self.sent(value) for value in node.values]
        return node

    def visit_DictComp(self, node: ast.DictComp) -> ast.DictComp:
        self.generic_visit(node)
        if node in self.displays:
            node.value = self.sent(node.value)
        return node

    def visit_List(self, node: ast.List) -> ast.List:
        self.generic_visit(node)
        for item in node.elts if node in self.displays else []:
            self.pair(item)
        return node

    def visit_ListComp(self, node: ast.ListComp) -> ast.ListComp:
        self.generic_visit(node)
        if node in self.displays:
            self.pair(node.elt)
        return node

    def visit_Assign(self, node: ast.Assign) -> ast.Assign:
        self.generic_visit(node)
        if named(filled(node), self.kept):
            node.value = self.sent(node.value)
        return node

    def visit_Call(self, node: ast.Call) -> ast.Call:
        self.generic_visit(node)
        if named(filled(node), self.kept):
            self.pair(node.args[0])
        return node


def text_of(path: ast.expr) -> ast.expr:
    return called("str", [path], path)


def read_uploads(tree: ast.Module) -> None:
    seen = set[ast.AST]()
    for n in walk(tree):
        if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n not in seen:
            nodes = [*walk(n)]
            seen.update(nodes)
            Uploads(nodes).visit(n)
    Uploads([n for s in tree.body if not isinstance(s, DEFINED) for n in walk(s)]).visit(tree)


SHAPE_SOURCE = r"""
def ttw__http_item_$name(value: tuple[$types]) -> tuple[str, bytes, str]:
    return ttw__http_file(value[0]), ttw__http_content_either(value[1]), $kind
"""
FILES_SOURCE = r"""
class HttpPart:
    def __init__(self, name: str, file: str, content: bytes, kind: str) -> None:
        self.name: str = name
        self.file: str = file
        self.content: bytes = content
        self.kind: str = kind


def ttw__http_item(value: inout[HttpT]) -> tuple[str, bytes, str]:
    return "", value.getvalue()[value.tell():], ""


def ttw__http_item_bytes(value: bytes) -> tuple[str, bytes, str]:
    return "", value, ""


def ttw__http_item_text(value: str) -> tuple[str, bytes, str]:
    return "", value.encode(), ""


def ttw__http_item_either(value: bytes | str) -> tuple[str, bytes, str]:
    return "", ttw__http_content_either(value), ""


def ttw__http_file(name: str | None) -> str:
    return "\0" if name is None else name


def ttw__http_parts(files: Sequence[tuple[str, HttpT]]) -> list[HttpPart]:
    parts: list[HttpPart] = []
    for name, value in files:
        file, content, kind = ttw__http_item(value)
        parts.append(HttpPart(name, file, content, kind))
    return parts


def ttw__http_parts__mapping(files: Mapping[str, HttpT]) -> list[HttpPart]:
    parts: list[HttpPart] = []
    for name, value in files.items():
        file, content, kind = ttw__http_item(value)
        parts.append(HttpPart(name, file, content, kind))
    return parts


def ttw__http_parts__maybe(files: dict[str, HttpT] | None) -> list[HttpPart]:
    return [] if files is None else ttw__http_parts__mapping(files)


def ttw__http_content(value: inout[HttpT]) -> bytes:
    return value.read()


def ttw__http_content_bytes(value: bytes) -> bytes:
    return value


def ttw__http_content_text(value: str) -> bytes:
    return value.encode()


def ttw__http_content_either(value: bytes | str) -> bytes:
    if isinstance(value, str):
        return value.encode()
    return value


def ttw__http_base(path: str) -> str:
    return os.path.basename(path)


def ttw__http_opened(path: str) -> tuple[str, bytes, str]:
    with open(path, "rb") as f:
        return os.path.basename(path), f.read(), ""


def ttw__http_quoted(text: str) -> str:
    return text.replace('"', "%22").replace("\r", "%0D").replace("\n", "%0A")


def ttw__http_multipart(fields: list[tuple[str, str]], parts: list[HttpPart]) -> tuple[bytes, str]:
    boundary = os.urandom(16).hex()
    body = b""
    for name, value in fields:
        head = f'--{boundary}\r\nContent-Disposition: form-data; name="{ttw__http_quoted(name)}"\r\n\r\n'
        body += head.encode() + value.encode() + b"\r\n"
    for part in parts:
        head = f'--{boundary}\r\nContent-Disposition: form-data; name="{ttw__http_quoted(part.name)}"'
        if part.file != "\0":
            head += f'; filename="{ttw__http_quoted(part.file or part.name)}"'
        if part.kind != "":
            head += f"\r\nContent-Type: {part.kind}"
        body += head.encode() + b"\r\n\r\n" + part.content + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"
"""


def files_source() -> str:
    shapes = [
        render(
            SHAPE_SOURCE,
            name=name,
            types=", ".join(WRITTEN[t] for t in shape),
            kind="value[2]" if name.endswith("_typed") else '""',
        )
        for name, shape in SHAPES.items()
    ]
    return FILES_SOURCE + "\n".join(shapes)
