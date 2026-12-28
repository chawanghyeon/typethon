import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.library import Forms, Library, Rewriting, defined_in, internal_name
from typethon.middle.types import EnumT
from typethon.syntax.astutil import placed
from typethon.syntax.calls import call_args
from typethon.syntax.expressions import is_none, named
from typethon.syntax.scopes import names_elsewhere
from typethon.syntax.statements import assigned_call, assigned_target
from typethon.syntax.walk import walk

MODULE = "configparser"
PARSERS = ("ConfigParser", "RawConfigParser")
INTERPOLATION = "a parser expands `%(name)s`, or nothing with `interpolation=None`"
EXPANDS = "leave `interpolation` out, or write `interpolation=None`"


class ConfigparserForms(Forms):
    def __init__(self, program: Rewriting, tree: ast.Module) -> None:
        super().__init__(program, tree)
        parsers = self.parser_names(tree)
        self.parsers = {n.id if isinstance(n, ast.Name) else n.arg for n in parsers}
        self.others = names_elsewhere(tree, parsers)

    def is_parser(self, e: ast.expr | None) -> bool:
        module, name = (None if e is None else self.program.target(e)) or ("", "")
        return module == MODULE and name in PARSERS

    def parser_names(self, tree: ast.Module) -> list[ast.Name | ast.arg]:
        found: list[ast.Name | ast.arg] = []
        for node in walk(tree):
            call = assigned_call(node) if isinstance(node, ast.stmt) else None
            target = assigned_target(node) if isinstance(node, ast.Assign | ast.AnnAssign) else None
            if call is not None and isinstance(target, ast.Name) and self.is_parser(call.func):
                found.append(target)
            if isinstance(node, ast.arg) and self.is_parser(node.annotation):
                found.append(node)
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
        if func.attr != "write" or not named(func.value, self.parsers) or func.value in self.others:
            return None
        spaced = all(k.arg == "space_around_delimiters" for k in node.keywords)
        if not node.args or len(node.args) + len(node.keywords) > 2 or not spaced:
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
    marks=(EnumT(internal_name(MODULE, "Unset")),),
    same_as={name: ("io", name) for name in ("TextIO", "TextIOWrapper", "text_lines")},
)
