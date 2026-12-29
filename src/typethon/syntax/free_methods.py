import ast
import re
from dataclasses import dataclass, replace
from itertools import pairwise

from typethon.diagnostics.errors import Applicability, Edit, Fix, Span, help_only, source_lines, span_of
from typethon.diagnostics.private_names import written_tree
from typethon.syntax.annotation_parts import name_of
from typethon.syntax.calls import called_name
from typethon.syntax.declarations import classes_by_name, decorated_by, definition_names, functions_by_name
from typethon.syntax.expressions import named
from typethon.syntax.names import is_dunder, names_within, read_names, stored_attributes
from typethon.syntax.rebinding import Position, end, mentions, outside_texts, path_to, reads_as, start
from typethon.syntax.scopes import bound_names
from typethon.syntax.statements import assigned_name, assigned_value
from typethon.syntax.walk import Transformer, copied, parents_in, walk

Method = ast.FunctionDef | ast.AsyncFunctionDef
Reads = dict[str, list[ast.Attribute]]
AFTER_RECEIVER = re.compile(rb"\s*(,\s*)?")
MARK = "@staticmethod"


@dataclass(frozen=True)
class Site:
    tree: ast.Module
    cls: ast.ClassDef
    stmt: ast.stmt
    receiver: str
    ready: frozenset[str]
    source: str

    @property
    def methods(self) -> dict[str, Method]:
        return functions_by_name(self.cls.body)


def site_of(source: str, place: Position) -> Site | None:
    tree = written_tree(source)
    for outer, inner in pairwise(path_to(tree, place)):
        cls, init = outer.parent, inner.parent
        if isinstance(cls, ast.ClassDef) and isinstance(init, ast.FunctionDef) and init.args.args:
            receiver = init.args.args[0].arg
            stored = [n for s in inner.block[: inner.index] for n in stored_attributes(s)]
            ready = frozenset(n.attr for n in stored if named(n.value, (receiver,)))
            return Site(tree, cls, inner.stmt, receiver, ready, source)
    return None


def constants_of(cls: ast.ClassDef) -> set[str]:
    named_so = {assigned_name(s) or "" for s in cls.body if assigned_value(s) is not None}
    return named_so - {n.attr for n in stored_attributes(cls)}


def bases_of(classes: dict[str, ast.ClassDef], name: str) -> set[str]:
    seen, work = set[str](), [name]
    while work:
        held = classes.get(work.pop())
        found = {name_of(b) for b in held.bases} - seen if held is not None else set[str]()
        seen |= found
        work += found
    return seen


def defined_in_kin(site: Site) -> set[str]:
    classes, name = classes_by_name(walk(site.tree)), site.cls.name
    above = bases_of(classes, name)
    kin = [c for n, c in classes.items() if n in above or name in bases_of(classes, n)]
    return {part for c in kin for part in {*definition_names(c.body), *constants_of(c)}}


def shares_class(method: Method) -> bool:
    return decorated_by(method, "staticmethod") or decorated_by(method, "classmethod")


def receiver_reads(method: Method) -> list[ast.Attribute] | None:
    receiver, parents = method.args.args[0], parents_in(method)
    names = mentions(method, receiver.arg)
    held = [parents[n] for n in names]
    plain = [n for n in held if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load)]
    again = any(isinstance(n, ast.arg) and n.arg == receiver.arg and n is not receiver for n in walk(method))
    return None if again or len(plain) < len(names) else plain


def can_leave(site: Site, method: Method) -> bool:
    classes = classes_by_name(walk(site.tree))
    called_through = [n for n in walk(site.tree) if isinstance(n, ast.Attribute) and named(n.value, classes)]
    plain = not method.decorator_list and not method.args.posonlyargs and bool(method.args.args)
    apart = "super" not in read_names(method) and site.cls.name not in bound_names(method)
    return plain and apart and not is_dunder(method.name) and all(n.attr != method.name for n in called_through)


def freed(site: Site, first: str) -> Reads | None:
    found: Reads = {}
    work, methods = [first], site.methods
    while work:
        name = work.pop()
        method = methods.get(name)
        if name in found or (method is not None and shares_class(method)):
            continue
        reads = receiver_reads(method) if method is not None and can_leave(site, method) else None
        if reads is None:
            return None
        found[name] = reads
        work += [n.attr for n in reads if n.attr in methods]
    known = {*found, *(n.attr for reads in found.values() for n in reads)}
    return None if known & defined_in_kin(site) else found


def whole_uses(site: Site) -> list[ast.AST]:
    parents, methods = parents_in(site.stmt), site.methods
    held = [parents[n] for n in mentions(site.stmt, site.receiver)]
    own = {name for name, method in methods.items() if not shares_class(method)}
    whole = [n for n in held if not isinstance(n, ast.Attribute) or n.attr in own]
    return [n for n in whole if called_name(n) != "type"]


def direct_calls(site: Site) -> dict[str, list[ast.Call]] | None:
    parents, outside = parents_in(site.stmt), set(outside_texts(site.stmt))
    calls: dict[str, list[ast.Call]] = {}
    for use in whole_uses(site):
        call = parents.get(use)
        if not isinstance(use, ast.Attribute) or not isinstance(call, ast.Call) or call.func is not use:
            return None
        if call not in outside:
            return None
        calls.setdefault(use.attr, []).append(call)
    return calls


def own_calls(site: Site, name: str, found: Reads) -> list[tuple[str, ast.Call]] | None:
    held: list[tuple[str, ast.Call]] = []
    for method in [m for n, m in site.methods.items() if n not in found and m.args.args and not shares_class(m)]:
        receiver, outside = method.args.args[0].arg, {n for s in method.body for n in outside_texts(s)}
        own = {*mentions(method, receiver)}
        held += [(receiver, n) for n in outside if isinstance(n, ast.Call) and calls_method(n, name, own)]
    asked = [n for n in walk(site.tree) if isinstance(n, ast.Attribute) and n.attr == name]
    return held if len(held) == len(asked) else None


def calls_method(call: ast.Call, name: str, receivers: set[ast.Name]) -> bool:
    return isinstance(call.func, ast.Attribute) and call.func.attr == name and call.func.value in receivers


def fields_taken(site: Site, name: str, found: Reads) -> list[str] | None:
    given = {*site.methods, *constants_of(site.cls)}
    taken = list(dict.fromkeys(n.attr for n in found[name] if n.attr not in given))
    others = {n.attr for method, reads in found.items() if method != name for n in reads} - given
    if not taken or others:
        return None if others else taken
    used = {n.id for n in names_within(site.methods[name])} | bound_names(site.methods[name])
    ready = site.ready.issuperset(taken) and not used & {*taken}
    return taken if ready and own_calls(site, name, found) is not None else None


def edit_at(node: ast.expr | ast.stmt, text: str) -> Edit:
    return Edit(Span(*start(node), *end(node)), text)


def receiver_edit(lines: list[str], method: Method, taken: list[str]) -> Edit:
    held, rest = span_of(method.args.args[0]), method.args.args[1:]
    if taken:
        return Edit(held, ", ".join(taken))
    if rest:
        return Edit(Span(held.line, held.col, *start(rest[0])), "")
    after = AFTER_RECEIVER.match(lines[held.end_line - 1].encode(), held.end_col)
    return Edit(replace(held, end_col=after.end() if after else held.end_col), "")


def argument_edit(lines: list[str], call: ast.Call, taken: list[str], receiver: str) -> Edit | None:
    line, col = end(call.func)
    if lines[line - 1].encode()[col : col + 1] != b"(" or any(isinstance(a, ast.GeneratorExp) for a in call.args):
        return None
    text = ", ".join(f"{receiver}.{field}" for field in taken)
    return Edit(Span(line, col + 1, line, col + 1), f"{text}, " if call.args or call.keywords else text)


class FreedReads(Transformer):
    def __init__(self, receiver: str, turned: dict[str, str]) -> None:
        self.receiver = receiver
        self.turned = turned

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if named(node.value, (self.receiver,)):
            return ast.parse(self.turned[node.attr], mode="eval").body
        self.generic_visit(node)
        return node


def text_freed(source: str, node: ast.JoinedStr, receiver: str, turned: dict[str, str]) -> str | None:
    read = re.compile(rf"(?<![\w.]){re.escape(receiver)}\.(\w+)")
    text = read.sub(lambda m: turned.get(m.group(1), m.group()), ast.get_source_segment(source, node) or "")
    return text if reads_as(source, node, text, FreedReads(receiver, turned).visit(copied(node))) else None


def body_edits(site: Site, method: Method, reads: list[ast.Attribute], taken: list[str]) -> list[Edit] | None:
    receiver, parts = method.args.args[0].arg, [n for s in method.body for n in outside_texts(s)]
    turned = {n.attr: n.attr if n.attr in taken else f"{site.cls.name}.{n.attr}" for n in reads}
    texts = [n for n in parts if isinstance(n, ast.JoinedStr) and mentions(n, receiver)]
    made = [(n, text) for n in texts if (text := text_freed(site.source, n, receiver, turned)) is not None]
    if len(made) < len(texts):
        return None
    outside = set(parts)
    plain = [edit_at(n, n.attr) if n.attr in taken else edit_at(n.value, site.cls.name) for n in reads if n in outside]
    return [*plain, *(edit_at(n, text) for n, text in made)]


def method_edits(
    site: Site, lines: list[str], name: str, reads: list[ast.Attribute], taken: list[str]
) -> list[Edit] | None:
    method = site.methods[name]
    turned = body_edits(site, method, reads, taken)
    if turned is None:
        return None
    line, col = start(method)
    marked = Edit(Span(line, col, line, col), f"{MARK}\n{lines[line - 1][:col]}")
    return [marked, receiver_edit(lines, method, taken), *turned]


def one_method(site: Site, lines: list[str], name: str) -> tuple[str, list[Edit]] | None:
    found = freed(site, name)
    taken = None if found is None else fields_taken(site, name, found)
    if found is None or taken is None:
        return None
    own = [method_edits(site, lines, m, reads, taken if m == name else []) for m, reads in found.items()]
    if None in own:
        return None
    edits = [e for each in own for e in each or ()]
    calls = own_calls(site, name, found) or [] if taken else []
    given_first = [argument_edit(lines, call, taken, receiver) for receiver, call in calls]
    if None in given_first:
        return None
    edits += [e for e in given_first if e is not None]
    given = " that takes " + ", ".join(f"`{field}`" for field in taken) if taken else ""
    return f"make `{name}` a `{MARK}`{given}", edits


def without_receiver(source: str, place: Position, file: int | None) -> Fix | None:
    site = site_of(source, place)
    calls = direct_calls(site) if site is not None and site.cls in site.tree.body else None
    if site is None or not calls:
        return None
    lines = source_lines(source)
    made = [one_method(site, lines, name) for name in calls]
    known = [part for part in made if part is not None]
    if len(known) < len(made):
        return None
    edits = dict.fromkeys(e for _, own in known for e in own)
    kind = Applicability.SAFE if all(e.content.strip() in ("", MARK) for e in edits) else Applicability.UNSAFE
    here = tuple(replace(e, span=replace(e.span, file=file)) for e in edits)
    return Fix(" and ".join(text for text, _ in known), kind, here)


def start_before(source: str, place: Position, field: str) -> Fix:
    site, before = site_of(source, place), f"assign `self.{field}` before it"
    uses = whole_uses(site) if site is not None else []
    methods = sorted({n.attr for n in uses if isinstance(n, ast.Attribute)})
    if site is None or not uses or any(site.methods[name].decorator_list for name in methods):
        return help_only(before)
    if not methods:
        return help_only(f"{before}, or hand over the fields that are needed in place of the whole object")
    return help_only(
        f"{before}, with an empty value where there is none yet, "
        f"or make `{methods[0]}` a `{MARK}` that takes the fields it reads"
    )
