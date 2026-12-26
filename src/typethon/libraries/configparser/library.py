import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.library import Forms, Library, Rewriting, defined_in
from typethon.syntax.astutil import placed
from typethon.syntax.calls import call_args
from typethon.syntax.expressions import is_none
from typethon.syntax.statements import assigned_call, assigned_name
from typethon.syntax.walk import walk

MODULE = "configparser"
PARSERS = ("ConfigParser", "RawConfigParser")
INTERPOLATION = "a parser expands `%(name)s`, or nothing with `interpolation=None`"
EXPANDS = "leave `interpolation` out, or write `interpolation=None`"


class ConfigparserForms(Forms):
    def __init__(self, program: Rewriting, tree: ast.Module) -> None:
        super().__init__(program, tree)
        self.parsers = self.parser_names(tree)

    def is_parser(self, e: ast.expr | None) -> bool:
        module, name = (None if e is None else self.program.target(e)) or ("", "")
        return module == MODULE and name in PARSERS

    def parser_names(self, tree: ast.Module) -> set[str]:
        found: set[str] = set()
        for node in walk(tree):
            call = assigned_call(node) if isinstance(node, ast.stmt) else None
            name = assigned_name(node)
            if call is not None and name is not None and self.is_parser(call.func):
                found.add(name)
            if isinstance(node, ast.arg) and self.is_parser(node.annotation):
                found.add(node.arg)
        return found

    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        if name in PARSERS:
            node.keywords = [self.expanding(kw) for kw in node.keywords]
        return None

    def expanding(self, kw: ast.keyword) -> ast.keyword:
        if kw.arg != "interpolation":
            return kw
        if not is_none(kw.value):
            problem = error_at(kw.value, Code.UNSUPPORTED_SYNTAX, INTERPOLATION, help_only(EXPANDS))
            self.program.problems.append(problem)
        return placed(ast.keyword("$expands", placed(ast.Constant(False), kw.value)), kw)

    def method(self, node: ast.Call, func: ast.Attribute) -> ast.expr | None:
        if func.attr != "write" or not isinstance(func.value, ast.Name) or func.value.id not in self.parsers:
            return None
        named = all(k.arg == "space_around_delimiters" for k in node.keywords)
        if not node.args or len(node.args) + len(node.keywords) > 2 or not named:
            return None
        sink, *rest = call_args(node)
        formatted = placed(ast.Attribute(func.value, "$format_ini", ast.Load()), node)
        text = placed(ast.Call(formatted, rest, []), node)
        write = placed(ast.Attribute(sink, "write", ast.Load()), node)
        return self.program.visit(placed(ast.Call(write, [text], []), node))


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    forms=ConfigparserForms,
    same_as={name: ("io", name) for name in ("TextIO", "TextIOWrapper", "text_lines")},
)
